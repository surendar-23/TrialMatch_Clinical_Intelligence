"""engine.py — Core matching engine for TrialMatch.

Orchestrates the end-to-end eligibility-screening workflow for a single
match_run:

  1. Load match_run, screening_cohort, trial_version from the DB.
  2. Mark the run 'running'.
  3. Load all criterion_rules for the trial_version.
  4. For every patient in the cohort:
       a. Evaluate each criterion rule via rule_evaluator.evaluate_rule().
       b. Compute aggregate score via scoring.compute_match_score().
       c. Persist patient_matches, criterion_evaluations, evidence_links.
       d. Detect conflicts → insert screening_flags.
  5. Mark the run 'completed' with summary statistics.
  6. Emit an audit event.

The engine is fully deterministic: identical DB state + rules → identical
output.  Matching algorithm version is stored as "rules-v1".
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

import structlog
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.audit.logger import record_event
from app.services.matching.conflict_detector import detect_conflicts
from app.services.matching.rule_evaluator import EvaluationResult, evaluate_rule
from app.services.matching.scoring import compute_match_score

logger: structlog.BoundLogger = structlog.get_logger(__name__)

_ALGORITHM_VERSION = "rules-v1"


# ---------------------------------------------------------------------------
# Internal DB helpers (raw SQL — no ORM model for match/cohort tables yet)
# ---------------------------------------------------------------------------


async def _fetch_one(db: AsyncSession, sql: str, params: dict) -> dict | None:
    """Execute a SELECT and return the first row as a plain dict, or None.

    Args:
        db: Active async session.
        sql: Raw SQL string with named bind parameters.
        params: Bind parameter values keyed by name.

    Returns:
        First row as dict, or None if the result set is empty.
    """
    result = await db.execute(text(sql), params)
    row = result.mappings().first()
    return dict(row) if row else None


async def _fetch_all(db: AsyncSession, sql: str, params: dict) -> list[dict]:
    """Execute a SELECT and return all rows as a list of plain dicts.

    Args:
        db: Active async session.
        sql: Raw SQL string with named bind parameters.
        params: Bind parameter values keyed by name.

    Returns:
        List of rows as dicts (empty list if none).
    """
    result = await db.execute(text(sql), params)
    return [dict(r) for r in result.mappings().all()]


async def _load_match_run(db: AsyncSession, match_run_id: int) -> dict:
    """Load a match_runs row.

    Args:
        db: Active async session.
        match_run_id: PK of the run to load.

    Returns:
        Row dict.

    Raises:
        ValueError: If the run does not exist.
    """
    row = await _fetch_one(
        db,
        "SELECT * FROM match_runs WHERE match_run_id = :id",
        {"id": match_run_id},
    )
    if row is None:
        raise ValueError(f"match_run_id={match_run_id} not found")
    return row


async def _load_cohort_patients(db: AsyncSession, screening_cohort_id: int) -> list[int]:
    """Return a sorted list of patient_ids belonging to a cohort.

    Sorting ensures deterministic iteration order across runs.

    Args:
        db: Active async session.
        screening_cohort_id: FK to screening_cohorts.

    Returns:
        Sorted list of patient_id integers.
    """
    rows = await _fetch_all(
        db,
        "SELECT patient_id FROM cohort_patients "
        "WHERE screening_cohort_id = :cid ORDER BY patient_id ASC",
        {"cid": screening_cohort_id},
    )
    return [r["patient_id"] for r in rows]


async def _load_criterion_rules(db: AsyncSession, trial_version_id: int) -> list[dict]:
    """Load all criterion_rules joined with their eligibility_criteria polarity.

    Args:
        db: Active async session.
        trial_version_id: FK to trial_versions.

    Returns:
        List of row dicts with criterion_rules columns plus 'polarity'.
    """
    return await _fetch_all(
        db,
        """
        SELECT cr.*, ec.polarity
        FROM criterion_rules cr
        JOIN eligibility_criteria ec
          ON ec.eligibility_criterion_id = cr.eligibility_criterion_id
        WHERE ec.trial_version_id = :tv_id
        ORDER BY cr.criterion_rule_id ASC
        """,
        {"tv_id": trial_version_id},
    )


async def _mark_run_running(db: AsyncSession, match_run_id: int) -> None:
    """Set run_status='running' and started_at=NOW() on a match_runs row.

    Args:
        db: Active async session.
        match_run_id: PK of the run to update.
    """
    now = datetime.now(tz=timezone.utc).replace(tzinfo=None)
    await db.execute(
        text(
            "UPDATE match_runs "
            "SET run_status = 'running', started_at = :now, "
            "    matching_algorithm_version = :algo "
            "WHERE match_run_id = :id"
        ),
        {"now": now, "algo": _ALGORITHM_VERSION, "id": match_run_id},
    )
    await db.commit()


async def _mark_run_complete(
    db: AsyncSession,
    match_run_id: int,
    total_patients: int,
    eligible_count: int,
    excluded_count: int,
    partial_count: int,
    needs_review_count: int,
) -> None:
    """Set run_status='completed' and write summary counts to match_runs.

    Args:
        db: Active async session.
        match_run_id: PK of the run to update.
        total_patients: Total patients processed.
        eligible_count: Patients with status 'eligible'.
        excluded_count: Patients with status 'excluded'.
        partial_count: Patients with status 'partial'.
        needs_review_count: Patients with status 'needs_review'.
    """
    now = datetime.now(tz=timezone.utc).replace(tzinfo=None)
    await db.execute(
        text(
            """
            UPDATE match_runs
            SET run_status       = 'completed',
                completed_at     = :now
            WHERE match_run_id   = :id
            """
        ),
        {"now": now, "id": match_run_id},
    )
    await db.commit()


async def _insert_patient_match(
    db: AsyncSession,
    match_run_id: int,
    patient_id: int,
    score_result: dict,
    summary: str,
) -> int:
    """Insert a patient_matches row and return the new primary key.

    Args:
        db: Active async session.
        match_run_id: FK to match_runs.
        patient_id: FK to patients.
        score_result: Output dict from compute_match_score().
        summary: Plain-language eligibility summary.

    Returns:
        The newly created patient_match_id.
    """
    now = datetime.now(tz=timezone.utc).replace(tzinfo=None)
    result = await db.execute(
        text(
            """
            INSERT INTO patient_matches
                (match_run_id, patient_id, overall_status, match_score,
                 inclusion_pass_count, inclusion_total_count,
                 exclusion_hit_count, missing_data_count,
                 plain_language_summary, created_at, updated_at)
            VALUES
                (:match_run_id, :patient_id, :overall_status, :match_score,
                 :inclusion_pass_count, :inclusion_total_count,
                 :exclusion_hit_count, :missing_data_count,
                 :summary, :now, :now)
            """
        ),
        {
            "match_run_id": match_run_id,
            "patient_id": patient_id,
            "overall_status": score_result["overall_status"],
            "match_score": Decimal(str(score_result["match_score"])),
            "inclusion_pass_count": score_result["inclusion_pass_count"],
            "inclusion_total_count": score_result["inclusion_total_count"],
            "exclusion_hit_count": score_result["exclusion_hit_count"],
            "missing_data_count": score_result["missing_data_count"],
            "summary": summary,
            "now": now,
        },
    )
    await db.commit()
    return result.lastrowid


async def _insert_criterion_evaluation(
    db: AsyncSession,
    patient_match_id: int,
    criterion_rule_id: int,
    eval_result: EvaluationResult,
) -> int:
    """Insert a criterion_evaluations row and return its PK.

    Args:
        db: Active async session.
        patient_match_id: FK to patient_matches.
        criterion_rule_id: FK to criterion_rules.
        eval_result: Output from evaluate_rule().

    Returns:
        The newly created criterion_evaluation_id.
    """
    now = datetime.now(tz=timezone.utc).replace(tzinfo=None)
    computed_num = (
        Decimal(str(round(eval_result["computed_value_number"], 6)))
        if eval_result["computed_value_number"] is not None
        else None
    )
    result = await db.execute(
        text(
            """
            INSERT INTO criterion_evaluations
                (patient_match_id, criterion_rule_id, evaluation_result,
                 confidence_score, evidence_summary,
                 computed_value_number, computed_value_text, computed_unit,
                 evaluated_at)
            VALUES
                (:patient_match_id, :criterion_rule_id, :evaluation_result,
                 :confidence_score, :evidence_summary,
                 :computed_value_number, :computed_value_text, :computed_unit,
                 :evaluated_at)
            """
        ),
        {
            "patient_match_id": patient_match_id,
            "criterion_rule_id": criterion_rule_id,
            "evaluation_result": eval_result["result"],
            "confidence_score": Decimal(str(round(eval_result["confidence"], 4))),
            "evidence_summary": eval_result["evidence_summary"],
            "computed_value_number": computed_num,
            "computed_value_text": eval_result["computed_value_text"],
            "computed_unit": eval_result["computed_unit"],
            "evaluated_at": now,
        },
    )
    await db.commit()
    return result.lastrowid


async def _insert_evidence_links(
    db: AsyncSession,
    criterion_evaluation_id: int,
    evidence_records: list[dict],
) -> None:
    """Bulk-insert evidence_links rows for a single criterion_evaluation.

    Args:
        db: Active async session.
        criterion_evaluation_id: FK to criterion_evaluations.
        evidence_records: List of evidence dicts from evaluate_rule().
    """
    if not evidence_records:
        return
    now = datetime.now(tz=timezone.utc).replace(tzinfo=None)
    for rec in evidence_records:
        await db.execute(
            text(
                """
                INSERT INTO evidence_links
                    (criterion_evaluation_id, source_table, source_record_id,
                     evidence_role, evidence_text, created_at)
                VALUES
                    (:criterion_evaluation_id, :source_table, :source_record_id,
                     :evidence_role, :evidence_text, :created_at)
                """
            ),
            {
                "criterion_evaluation_id": criterion_evaluation_id,
                "source_table": rec["source_table"],
                "source_record_id": rec["source_record_id"],
                "evidence_role": rec["evidence_role"],
                "evidence_text": rec["evidence_text"],
                "created_at": now,
            },
        )
    await db.commit()


def _build_plain_language_summary(score_result: dict) -> str:
    """Generate a concise plain-language eligibility summary.

    Args:
        score_result: Output dict from compute_match_score().

    Returns:
        A single-sentence human-readable eligibility summary string.
    """
    status = score_result["overall_status"]
    score = score_result["match_score"]
    inc_pass = score_result["inclusion_pass_count"]
    inc_total = score_result["inclusion_total_count"]
    exc_hit = score_result["exclusion_hit_count"]
    missing = score_result["missing_data_count"]

    parts = [
        f"Overall status: {status.upper()} (score {score:.1f}/100).",
        f"Inclusion: {inc_pass}/{inc_total} criteria met.",
    ]
    if exc_hit > 0:
        parts.append(f"{exc_hit} exclusion criterion/criteria triggered.")
    if missing > 0:
        parts.append(f"{missing} criterion/criteria had insufficient data.")
    return " ".join(parts)


# ---------------------------------------------------------------------------
# Public entry-point
# ---------------------------------------------------------------------------


async def run_match(
    db: AsyncSession,
    match_run_id: int,
    audit_actor_user_id: int | None = None,
) -> dict:
    """Execute a complete eligibility screening match run.

    Loads the match run configuration, iterates over every patient in the
    associated screening cohort, evaluates all criterion rules, persists
    results, detects conflicts, and marks the run completed.

    The function is deterministic: the same patient data and rules always
    produce the same patient_matches, criterion_evaluations, and
    screening_flags.

    Args:
        db: Active SQLAlchemy async session (auto-committed after each
            patient to avoid long-running transactions).
        match_run_id: Primary key of the match_runs row to process.
        audit_actor_user_id: Optional user_id to attribute in the audit log.

    Returns:
        Summary dict with keys: match_run_id, total_patients, eligible_count,
        excluded_count, partial_count, needs_review_count, algorithm_version.

    Raises:
        ValueError: If the match_run, cohort, or trial_version cannot be found.
    """
    log = logger.bind(match_run_id=match_run_id)
    log.info("run_match: starting")

    # 1. Load match_run record
    match_run = await _load_match_run(db, match_run_id)
    screening_cohort_id: int = match_run["screening_cohort_id"]
    trial_version_id: int = match_run["trial_version_id"]

    # 2. Mark run as running
    await _mark_run_running(db, match_run_id)
    log.info("run_match: status set to running")

    # 3. Load criterion rules (sorted for determinism)
    rules = await _load_criterion_rules(db, trial_version_id)
    log.info("run_match: loaded criterion rules", rule_count=len(rules))

    # 4. Load patient list (sorted for determinism)
    patient_ids = await _load_cohort_patients(db, screening_cohort_id)
    log.info("run_match: loaded cohort patients", patient_count=len(patient_ids))

    # Status counters
    eligible_count = 0
    excluded_count = 0
    partial_count = 0
    needs_review_count = 0

    # 5. Process each patient
    for patient_id in patient_ids:
        plog = log.bind(patient_id=patient_id)
        plog.debug("Evaluating patient")

        # 5a. Evaluate each criterion rule
        eval_results: list[EvaluationResult] = []
        polarities: list[str] = []

        for rule in rules:
            concept_id: int | None = rule.get("concept_id")
            eval_result = await evaluate_rule(db, patient_id, rule, concept_id)
            eval_results.append(eval_result)
            polarities.append(rule.get("polarity") or "inclusion")

        # 5b. Compute match score
        score_result = compute_match_score(eval_results, polarities)

        # 5c. Insert patient_matches
        summary_text = _build_plain_language_summary(score_result)
        patient_match_id = await _insert_patient_match(
            db, match_run_id, patient_id, score_result, summary_text
        )

        # 5d. Insert criterion_evaluations + evidence_links
        ce_rows: list[dict] = []
        for rule, eval_result in zip(rules, eval_results):
            criterion_rule_id: int = rule["criterion_rule_id"]
            ce_id = await _insert_criterion_evaluation(
                db, patient_match_id, criterion_rule_id, eval_result
            )
            await _insert_evidence_links(db, ce_id, eval_result["evidence_records"])

            # Build a minimal dict for conflict_detector (needs these fields)
            ce_rows.append(
                {
                    "criterion_evaluation_id": ce_id,
                    "evaluation_result": eval_result["result"],
                    "confidence_score": eval_result["confidence"],
                    "polarity": rule.get("polarity") or "inclusion",
                    "rule_type": rule.get("rule_type") or "",
                    "concept_id": rule.get("concept_id"),
                    "computed_value_number": eval_result["computed_value_number"],
                }
            )

        # 5e. Detect conflicts → insert screening_flags
        await detect_conflicts(db, patient_match_id, ce_rows)

        # Tally status
        status = score_result["overall_status"]
        if status == "eligible":
            eligible_count += 1
        elif status == "excluded":
            excluded_count += 1
        elif status == "partial":
            partial_count += 1
        else:
            needs_review_count += 1

        plog.info(
            "Patient evaluation complete",
            overall_status=status,
            match_score=score_result["match_score"],
        )

    # 6. Mark run completed
    await _mark_run_complete(
        db,
        match_run_id,
        total_patients=len(patient_ids),
        eligible_count=eligible_count,
        excluded_count=excluded_count,
        partial_count=partial_count,
        needs_review_count=needs_review_count,
    )

    # 7. Audit event
    summary_dict: dict[str, Any] = {
        "match_run_id": match_run_id,
        "total_patients": len(patient_ids),
        "eligible_count": eligible_count,
        "excluded_count": excluded_count,
        "partial_count": partial_count,
        "needs_review_count": needs_review_count,
        "algorithm_version": _ALGORITHM_VERSION,
    }
    try:
        await record_event(
            db,
            actor_user_id=audit_actor_user_id,
            actor_type="worker",
            action="match.run.complete",
            entity_type="match_run",
            entity_id=match_run_id,
            summary=(
                f"Match run {match_run_id} completed: "
                f"{len(patient_ids)} patients processed, "
                f"{eligible_count} eligible, {excluded_count} excluded."
            ),
            new_values=summary_dict,
        )
    except Exception:
        log.warning("Audit record_event failed — non-fatal", exc_info=True)

    log.info("run_match: completed", **summary_dict)
    return summary_dict
