"""conflict_detector.py — Detect and persist eligibility screening flags.

Inspects a list of criterion_evaluations rows (as dicts) for four categories
of concern:
  1. Exclusion criteria that fired ('passed') — critical alert.
  2. Unknown results on mandatory criteria — warning.
  3. Low-confidence evaluations — info.
  4. Contradictory lab values for the same concept — data-quality warning.

Flags are inserted into the ``screening_flags`` table and the list of inserted
records is returned to the caller.
"""

from __future__ import annotations

from datetime import datetime, timezone

import structlog
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

logger: structlog.BoundLogger = structlog.get_logger(__name__)

# Confidence threshold below which a flag is raised.
_LOW_CONFIDENCE_THRESHOLD: float = 0.7


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


async def _insert_flag(
    db: AsyncSession,
    patient_match_id: int,
    criterion_evaluation_id: int | None,
    flag_category: str,
    severity: str,
    flag_text: str,
) -> dict:
    """Insert a single row into screening_flags and return it as a dict.

    Args:
        db: Active SQLAlchemy async session.
        patient_match_id: FK to patient_matches.
        criterion_evaluation_id: Optional FK to criterion_evaluations.
        flag_category: One of the FlagCategory literals.
        severity: 'info' | 'warning' | 'critical'.
        flag_text: Human-readable description of the flag (max 800 chars).

    Returns:
        Dict with the inserted screening_flag row data including screening_flag_id.
    """
    now = datetime.now(tz=timezone.utc).replace(tzinfo=None)
    result = await db.execute(
        text(
            """
            INSERT INTO screening_flags
                (patient_match_id, criterion_evaluation_id,
                 flag_category, severity, flag_text,
                 status, created_at)
            VALUES
                (:patient_match_id, :criterion_evaluation_id,
                 :flag_category, :severity, :flag_text,
                 'open', :created_at)
            """
        ),
        {
            "patient_match_id": patient_match_id,
            "criterion_evaluation_id": criterion_evaluation_id,
            "flag_category": flag_category,
            "severity": severity,
            "flag_text": flag_text[:800],
            "created_at": now,
        },
    )
    screening_flag_id = result.lastrowid  # works with MySQL

    return {
        "screening_flag_id": screening_flag_id,
        "patient_match_id": patient_match_id,
        "criterion_evaluation_id": criterion_evaluation_id,
        "flag_category": flag_category,
        "severity": severity,
        "flag_text": flag_text[:800],
        "status": "open",
        "created_at": now,
    }


# ---------------------------------------------------------------------------
# Public entry-point
# ---------------------------------------------------------------------------


async def detect_conflicts(
    db: AsyncSession,
    patient_match_id: int,
    evaluations: list[dict],
) -> list[dict]:
    """Detect conflicts in criterion evaluations and persist screening flags.

    Analyses all evaluations for:
    * Exclusion hits (result='passed' on an exclusion criterion) → critical.
    * Missing mandatory data (result='unknown') → warning.
    * Low model confidence (confidence_score < 0.7) → info.
    * Contradictory lab values for the same concept_id → data_quality warning.

    All detected flags are inserted into ``screening_flags`` in a single batch
    (individual INSERTs to capture lastrowid in MySQL).

    Args:
        db: Active SQLAlchemy async session.
        patient_match_id: FK to the patient_matches row being flagged.
        evaluations: List of criterion_evaluations row dicts.  Expected keys:
            criterion_evaluation_id, evaluation_result, confidence_score,
            polarity (inclusion|exclusion), concept_id (optional),
            rule_type (optional), computed_value_number (optional).

    Returns:
        List of inserted screening_flag dicts (may be empty if no conflicts).
    """
    log = logger.bind(patient_match_id=patient_match_id)
    inserted_flags: list[dict] = []

    # --- Track lab values per concept for contradiction detection ---
    # concept_id → list of (criterion_evaluation_id, computed_value_number, polarity)
    lab_values: dict[int, list[tuple[int, float, str]]] = {}

    for ev in evaluations:
        ev_id: int = ev.get("criterion_evaluation_id", 0)
        result: str = ev.get("evaluation_result", "unknown")
        confidence: float = float(ev.get("confidence_score", 1.0))
        polarity: str = (ev.get("polarity") or "inclusion").strip().lower()
        rule_type: str = (ev.get("rule_type") or "").strip().lower()
        concept_id: int | None = ev.get("concept_id")
        computed_val: float | None = ev.get("computed_value_number")

        # 1. Exclusion conflict — exclusion criterion passed
        if polarity == "exclusion" and result == "passed":
            log.warning(
                "Exclusion criterion fired",
                criterion_evaluation_id=ev_id,
            )
            flag = await _insert_flag(
                db,
                patient_match_id,
                ev_id,
                flag_category="exclusion_conflict",
                severity="critical",
                flag_text=(
                    f"Exclusion criterion (evaluation_id={ev_id}) result='passed'. "
                    "Patient meets an exclusion criterion and must be excluded."
                ),
            )
            inserted_flags.append(flag)

        # 2. Missing data on unknown result (treat all unknown as missing-mandatory)
        if result == "unknown":
            log.debug("Unknown result detected", criterion_evaluation_id=ev_id)
            flag = await _insert_flag(
                db,
                patient_match_id,
                ev_id,
                flag_category="missing_data",
                severity="warning",
                flag_text=(
                    f"Criterion evaluation_id={ev_id} result='unknown'. "
                    "Required data may be absent from the patient record."
                ),
            )
            inserted_flags.append(flag)

        # 3. Low confidence
        if confidence < _LOW_CONFIDENCE_THRESHOLD and result != "unknown":
            log.debug(
                "Low confidence score",
                criterion_evaluation_id=ev_id,
                confidence=confidence,
            )
            flag = await _insert_flag(
                db,
                patient_match_id,
                ev_id,
                flag_category="model_confidence",
                severity="info",
                flag_text=(
                    f"Criterion evaluation_id={ev_id} has confidence_score={confidence:.4f}, "
                    f"below threshold {_LOW_CONFIDENCE_THRESHOLD}. Manual review recommended."
                ),
            )
            inserted_flags.append(flag)

        # 4. Accumulate lab values for contradiction detection
        if rule_type == "lab_threshold" and concept_id is not None and computed_val is not None:
            lab_values.setdefault(concept_id, []).append((ev_id, computed_val, polarity))

    # --- Detect contradictory lab values for same concept among inclusion criteria ---
    for concept_id, entries in lab_values.items():
        inclusion_entries = [(eid, val) for eid, val, pol in entries if pol == "inclusion"]
        if len(inclusion_entries) < 2:
            continue

        vals = [val for _, val in inclusion_entries]
        val_min, val_max = min(vals), max(vals)
        # Flag if spread across more than 2× the min value (a heuristic for contradiction)
        if val_min > 0 and val_max / val_min >= 2.0:
            ev_ids_str = ", ".join(str(e) for e, _ in inclusion_entries)
            log.warning(
                "Contradictory lab values detected",
                concept_id=concept_id,
                val_min=val_min,
                val_max=val_max,
            )
            flag = await _insert_flag(
                db,
                patient_match_id,
                criterion_evaluation_id=None,
                flag_category="data_quality",
                severity="warning",
                flag_text=(
                    f"Contradictory lab values for concept_id={concept_id}: "
                    f"min={val_min:.4f}, max={val_max:.4f} across evaluations [{ev_ids_str}]. "
                    "Data quality review required."
                ),
            )
            inserted_flags.append(flag)

    log.info(
        "Conflict detection complete",
        flags_inserted=len(inserted_flags),
        patient_match_id=patient_match_id,
    )
    return inserted_flags
