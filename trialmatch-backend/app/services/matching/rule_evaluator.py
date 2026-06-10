"""rule_evaluator.py — Translates a criterion_rules row into an EvaluationResult.

Each rule_type maps to a dedicated async evaluator that queries the patient's
clinical data and compares it against the rule's thresholds/values.  The
function is fully deterministic: given the same DB state and rule it always
produces the same output.
"""

from __future__ import annotations

import operator as _op
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Literal, TypedDict

import structlog
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.patients import (
    Allergy,
    Condition,
    Medication,
    Observation,
    Patient,
    Procedure,
)

logger: structlog.BoundLogger = structlog.get_logger(__name__)

# ---------------------------------------------------------------------------
# Public TypedDict
# ---------------------------------------------------------------------------

EvidenceRecord = TypedDict(
    "EvidenceRecord",
    {
        "source_table": str,
        "source_record_id": int,
        "evidence_role": str,
        "evidence_text": str,
    },
)


class EvaluationResult(TypedDict):
    """Result of evaluating a single criterion rule against a patient."""

    result: Literal["passed", "failed", "unknown", "not_applicable"]
    confidence: float
    evidence_summary: str
    computed_value_number: float | None
    computed_value_text: str | None
    computed_unit: str | None
    evidence_records: list[EvidenceRecord]


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

_OPERATOR_MAP: dict[str, Any] = {
    ">=": _op.ge,
    "<=": _op.le,
    ">": _op.gt,
    "<": _op.lt,
    "=": _op.eq,
    "==": _op.eq,
    "!=": _op.ne,
}


def _unknown(reason: str = "Insufficient data") -> EvaluationResult:
    """Return a canonical unknown result.

    Args:
        reason: Human-readable explanation appended to the evidence_summary.

    Returns:
        An EvaluationResult with result='unknown' and confidence=0.5.
    """
    return EvaluationResult(
        result="unknown",
        confidence=0.5,
        evidence_summary=reason,
        computed_value_number=None,
        computed_value_text=None,
        computed_unit=None,
        evidence_records=[],
    )


def _apply_operator(op_symbol: str, lhs: Decimal, rhs: Decimal) -> bool:
    """Apply a comparison operator between two Decimal values.

    Args:
        op_symbol: Operator string such as '>=', '<', '='.
        lhs: Left-hand side value (patient data).
        rhs: Right-hand side value (rule threshold).

    Returns:
        Boolean result of the comparison, defaulting to False for unknown ops.
    """
    fn = _OPERATOR_MAP.get(op_symbol)
    if fn is None:
        return False
    return bool(fn(lhs, rhs))


def _cutoff(lookback_days: int | None) -> datetime | None:
    """Compute an optional lookback cutoff datetime in UTC.

    Args:
        lookback_days: Number of days to look back; None means no limit.

    Returns:
        A timezone-naive UTC datetime representing the cutoff, or None.
    """
    if lookback_days is None:
        return None
    return datetime.now(tz=timezone.utc).replace(tzinfo=None) - timedelta(days=lookback_days)


# ---------------------------------------------------------------------------
# Per-rule-type evaluators
# ---------------------------------------------------------------------------


async def _eval_age(
    db: AsyncSession,
    patient_id: int,
    rule: dict,
) -> EvaluationResult:
    """Evaluate min_age / max_age rules against the patient's date_of_birth.

    Args:
        db: Active SQLAlchemy async session.
        patient_id: Patient primary key.
        rule: criterion_rules row as a dict.

    Returns:
        EvaluationResult with age comparison outcome.
    """
    row = await db.get(Patient, patient_id)
    if row is None or row.date_of_birth is None:
        return _unknown("date_of_birth not available")

    today = date.today()
    dob: date = row.date_of_birth
    age_years = (today - dob).days / 365.25

    threshold = rule.get("value_number")
    if threshold is None:
        return _unknown("value_number not set on age rule")

    op_symbol = rule.get("operator_symbol", ">=")
    passed = _apply_operator(op_symbol, Decimal(str(round(age_years, 4))), Decimal(str(threshold)))

    return EvaluationResult(
        result="passed" if passed else "failed",
        confidence=1.0,
        evidence_summary=f"Patient age {age_years:.1f} years {op_symbol} {threshold}",
        computed_value_number=round(age_years, 4),
        computed_value_text=None,
        computed_unit="years",
        evidence_records=[
            {
                "source_table": "patients",
                "source_record_id": patient_id,
                "evidence_role": "supports" if passed else "contradicts",
                "evidence_text": f"date_of_birth={dob.isoformat()}, age={age_years:.1f}yr",
            }
        ],
    )


async def _eval_sex(
    db: AsyncSession,
    patient_id: int,
    rule: dict,
) -> EvaluationResult:
    """Evaluate sex rule against patient.sex_at_birth.

    Args:
        db: Active SQLAlchemy async session.
        patient_id: Patient primary key.
        rule: criterion_rules row as a dict.

    Returns:
        EvaluationResult comparing sex_at_birth to the rule's value_text.
    """
    row = await db.get(Patient, patient_id)
    if row is None:
        return _unknown("Patient record not found")

    expected = (rule.get("value_text") or "").strip().lower()
    actual = (row.sex_at_birth or "unknown").strip().lower()

    if actual == "unknown":
        return _unknown("sex_at_birth not recorded")

    passed = actual == expected
    return EvaluationResult(
        result="passed" if passed else "failed",
        confidence=1.0,
        evidence_summary=f"sex_at_birth='{actual}' vs required='{expected}'",
        computed_value_number=None,
        computed_value_text=actual,
        computed_unit=None,
        evidence_records=[
            {
                "source_table": "patients",
                "source_record_id": patient_id,
                "evidence_role": "supports" if passed else "contradicts",
                "evidence_text": f"sex_at_birth={actual}",
            }
        ],
    )


async def _eval_diagnosis(
    db: AsyncSession,
    patient_id: int,
    rule: dict,
    concept_id: int | None,
    present: bool,
) -> EvaluationResult:
    """Evaluate diagnosis_present / diagnosis_absent rules.

    Queries the conditions table filtered by concept_id and clinical_status
    ('active' counts as confirmed presence), optionally within a lookback window.

    Args:
        db: Active SQLAlchemy async session.
        patient_id: Patient primary key.
        rule: criterion_rules row as a dict.
        concept_id: Concept identifier to search; required.
        present: True if rule expects condition to be present.

    Returns:
        EvaluationResult indicating whether the diagnosis condition was met.
    """
    if concept_id is None:
        return _unknown("concept_id not set for diagnosis rule")

    cutoff = _cutoff(rule.get("lookback_days"))
    stmt = select(Condition).where(
        Condition.patient_id == patient_id,
        Condition.concept_id == concept_id,
        Condition.clinical_status == "active",
    )
    if cutoff is not None:
        stmt = stmt.where(Condition.onset_date >= cutoff.date())

    result = await db.execute(stmt)
    conditions = result.scalars().all()

    found = len(conditions) > 0
    passed = found if present else not found

    rule_label = "present" if present else "absent"
    found_label = "found" if found else "not found"
    evidence_records: list[EvidenceRecord] = [
        {
            "source_table": "conditions",
            "source_record_id": c.condition_id,
            "evidence_role": "supports" if passed else "contradicts",
            "evidence_text": (
                f"condition_id={c.condition_id} concept_id={concept_id} "
                f"status={c.clinical_status} onset={c.onset_date}"
            ),
        }
        for c in conditions
    ]

    return EvaluationResult(
        result="passed" if passed else "failed",
        confidence=0.9 if conditions else 0.6,
        evidence_summary=f"Diagnosis (concept {concept_id}) expected {rule_label}: {found_label}",
        computed_value_number=None,
        computed_value_text=found_label,
        computed_unit=None,
        evidence_records=evidence_records,
    )


async def _eval_lab(
    db: AsyncSession,
    patient_id: int,
    rule: dict,
    concept_id: int | None,
) -> EvaluationResult:
    """Evaluate lab_threshold rule against the most recent matching observation.

    Queries observations by concept_id within lookback_days, selects the most
    recent by effective_at, and compares its value_number to the rule threshold.

    Args:
        db: Active SQLAlchemy async session.
        patient_id: Patient primary key.
        rule: criterion_rules row as a dict.
        concept_id: LOINC or internal concept ID for the lab test.

    Returns:
        EvaluationResult with the comparison result or unknown if no data.
    """
    if concept_id is None:
        return _unknown("concept_id not set for lab_threshold rule")

    cutoff = _cutoff(rule.get("lookback_days"))
    stmt = (
        select(Observation)
        .where(
            Observation.patient_id == patient_id,
            Observation.concept_id == concept_id,
            Observation.value_number.is_not(None),
        )
        .order_by(Observation.effective_at.desc())
    )
    if cutoff is not None:
        stmt = stmt.where(Observation.effective_at >= cutoff)

    result = await db.execute(stmt)
    obs_list = result.scalars().all()

    if not obs_list:
        return _unknown(f"No lab observations found for concept_id={concept_id}")

    latest = obs_list[0]
    patient_val = Decimal(str(latest.value_number))

    threshold = rule.get("value_number")
    if threshold is None:
        return _unknown("value_number not set on lab_threshold rule")

    op_symbol = rule.get("operator_symbol", ">=")
    passed = _apply_operator(op_symbol, patient_val, Decimal(str(threshold)))

    unit = latest.unit or rule.get("unit") or ""
    return EvaluationResult(
        result="passed" if passed else "failed",
        confidence=0.95,
        evidence_summary=(
            f"Lab (concept {concept_id}) latest value {float(patient_val):.4f} {unit} "
            f"{op_symbol} {threshold}"
        ),
        computed_value_number=float(patient_val),
        computed_value_text=None,
        computed_unit=unit or None,
        evidence_records=[
            {
                "source_table": "observations",
                "source_record_id": latest.observation_id,
                "evidence_role": "supports" if passed else "contradicts",
                "evidence_text": (
                    f"observation_id={latest.observation_id} "
                    f"value={float(patient_val)} {unit} "
                    f"effective_at={latest.effective_at.isoformat()}"
                ),
            }
        ],
    )


async def _eval_medication(
    db: AsyncSession,
    patient_id: int,
    rule: dict,
    concept_id: int | None,
    present: bool,
) -> EvaluationResult:
    """Evaluate medication_present / medication_absent rules.

    Checks for an active medication matching concept_id.

    Args:
        db: Active SQLAlchemy async session.
        patient_id: Patient primary key.
        rule: criterion_rules row as a dict (unused beyond concept_id/present).
        concept_id: Drug concept identifier.
        present: True if the rule requires medication to be active.

    Returns:
        EvaluationResult indicating whether the medication condition was met.
    """
    if concept_id is None:
        return _unknown("concept_id not set for medication rule")

    stmt = select(Medication).where(
        Medication.patient_id == patient_id,
        Medication.concept_id == concept_id,
        Medication.status == "active",
    )
    result = await db.execute(stmt)
    meds = result.scalars().all()

    found = len(meds) > 0
    passed = found if present else not found

    rule_label = "present" if present else "absent"
    found_label = "found" if found else "not found"
    evidence_records: list[EvidenceRecord] = [
        {
            "source_table": "medications",
            "source_record_id": m.medication_id,
            "evidence_role": "supports" if passed else "contradicts",
            "evidence_text": (
                f"medication_id={m.medication_id} concept_id={concept_id} "
                f"status={m.status}"
            ),
        }
        for m in meds
    ]

    return EvaluationResult(
        result="passed" if passed else "failed",
        confidence=0.9 if meds else 0.6,
        evidence_summary=f"Medication (concept {concept_id}) expected {rule_label}: {found_label}",
        computed_value_number=None,
        computed_value_text=found_label,
        computed_unit=None,
        evidence_records=evidence_records,
    )


async def _eval_procedure(
    db: AsyncSession,
    patient_id: int,
    rule: dict,
    concept_id: int | None,
    present: bool,
) -> EvaluationResult:
    """Evaluate procedure_present / procedure_absent rules.

    Args:
        db: Active SQLAlchemy async session.
        patient_id: Patient primary key.
        rule: criterion_rules row as a dict.
        concept_id: Procedure concept identifier.
        present: True if the rule requires the procedure to have occurred.

    Returns:
        EvaluationResult indicating whether the procedure condition was met.
    """
    if concept_id is None:
        return _unknown("concept_id not set for procedure rule")

    cutoff = _cutoff(rule.get("lookback_days"))
    stmt = select(Procedure).where(
        Procedure.patient_id == patient_id,
        Procedure.concept_id == concept_id,
    )
    if cutoff is not None:
        stmt = stmt.where(Procedure.performed_at >= cutoff)

    result = await db.execute(stmt)
    procs = result.scalars().all()

    found = len(procs) > 0
    passed = found if present else not found

    rule_label = "present" if present else "absent"
    found_label = "found" if found else "not found"
    evidence_records: list[EvidenceRecord] = [
        {
            "source_table": "procedures",
            "source_record_id": p.procedure_id,
            "evidence_role": "supports" if passed else "contradicts",
            "evidence_text": (
                f"procedure_id={p.procedure_id} concept_id={concept_id} "
                f"performed_at={p.performed_at}"
            ),
        }
        for p in procs
    ]

    return EvaluationResult(
        result="passed" if passed else "failed",
        confidence=0.9 if procs else 0.6,
        evidence_summary=f"Procedure (concept {concept_id}) expected {rule_label}: {found_label}",
        computed_value_number=None,
        computed_value_text=found_label,
        computed_unit=None,
        evidence_records=evidence_records,
    )


async def _eval_allergy(
    db: AsyncSession,
    patient_id: int,
    rule: dict,
    concept_id: int | None,
    present: bool,
) -> EvaluationResult:
    """Evaluate allergy_present / allergy_absent rules.

    Args:
        db: Active SQLAlchemy async session.
        patient_id: Patient primary key.
        rule: criterion_rules row as a dict (unused beyond presence flag).
        concept_id: Allergen concept identifier.
        present: True if the rule requires the allergy to exist.

    Returns:
        EvaluationResult indicating whether the allergy condition was met.
    """
    if concept_id is None:
        return _unknown("concept_id not set for allergy rule")

    stmt = select(Allergy).where(
        Allergy.patient_id == patient_id,
        Allergy.concept_id == concept_id,
        Allergy.status == "active",
    )
    result = await db.execute(stmt)
    allergies = result.scalars().all()

    found = len(allergies) > 0
    passed = found if present else not found

    rule_label = "present" if present else "absent"
    found_label = "found" if found else "not found"
    evidence_records: list[EvidenceRecord] = [
        {
            "source_table": "allergies",
            "source_record_id": a.allergy_id,
            "evidence_role": "supports" if passed else "contradicts",
            "evidence_text": (
                f"allergy_id={a.allergy_id} concept_id={concept_id} severity={a.severity}"
            ),
        }
        for a in allergies
    ]

    return EvaluationResult(
        result="passed" if passed else "failed",
        confidence=0.9 if allergies else 0.6,
        evidence_summary=f"Allergy (concept {concept_id}) expected {rule_label}: {found_label}",
        computed_value_number=None,
        computed_value_text=found_label,
        computed_unit=None,
        evidence_records=evidence_records,
    )


# ---------------------------------------------------------------------------
# Public entry-point
# ---------------------------------------------------------------------------


async def evaluate_rule(
    db: AsyncSession,
    patient_id: int,
    rule: dict,
    concept_id: int | None,
) -> EvaluationResult:
    """Evaluate a single criterion_rules row against a patient's clinical data.

    Dispatches to a rule-type-specific evaluator.  Unknown or custom rule
    types return result='unknown' with confidence=0.5.

    Args:
        db: Active SQLAlchemy async session.
        patient_id: Primary key of the patient to evaluate.
        rule: A dict representation of a criterion_rules row (keys match
              column names: rule_type, operator_symbol, value_number,
              value_number_high, value_text, unit, lookback_days, etc.).
        concept_id: Optional concept_id from the criterion_rules row.

    Returns:
        An EvaluationResult TypedDict with result, confidence, evidence_summary,
        computed values, and a list of evidence_records for evidence_links.
    """
    rule_type: str = (rule.get("rule_type") or "").strip().lower()
    log = logger.bind(patient_id=patient_id, rule_type=rule_type, concept_id=concept_id)
    log.debug("Evaluating rule")

    try:
        if rule_type in ("min_age", "max_age"):
            return await _eval_age(db, patient_id, rule)

        if rule_type == "sex":
            return await _eval_sex(db, patient_id, rule)

        if rule_type == "diagnosis_present":
            return await _eval_diagnosis(db, patient_id, rule, concept_id, present=True)

        if rule_type == "diagnosis_absent":
            return await _eval_diagnosis(db, patient_id, rule, concept_id, present=False)

        if rule_type == "lab_threshold":
            return await _eval_lab(db, patient_id, rule, concept_id)

        if rule_type == "medication_present":
            return await _eval_medication(db, patient_id, rule, concept_id, present=True)

        if rule_type == "medication_absent":
            return await _eval_medication(db, patient_id, rule, concept_id, present=False)

        if rule_type == "procedure_present":
            return await _eval_procedure(db, patient_id, rule, concept_id, present=True)

        if rule_type == "procedure_absent":
            return await _eval_procedure(db, patient_id, rule, concept_id, present=False)

        if rule_type == "allergy_present":
            return await _eval_allergy(db, patient_id, rule, concept_id, present=True)

        if rule_type == "allergy_absent":
            return await _eval_allergy(db, patient_id, rule, concept_id, present=False)

        # custom / unknown rule types
        log.info("Unhandled rule_type — returning unknown", rule_type=rule_type)
        return _unknown(f"rule_type='{rule_type}' is not automatically evaluable")

    except Exception:
        log.error("Unexpected error during rule evaluation", exc_info=True)
        return _unknown("Evaluation error — see server logs")
