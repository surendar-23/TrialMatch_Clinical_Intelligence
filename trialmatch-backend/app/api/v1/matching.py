from __future__ import annotations

import datetime
from typing import Any

import structlog
from fastapi import APIRouter, Query, status
from sqlalchemy import text

from app.api.deps import DBSession
from app.core.exceptions import NotFoundError

log = structlog.get_logger()

router = APIRouter()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

async def _get_cohort_or_404(db: DBSession, cohort_id: int) -> dict[str, Any]:
    row = (await db.execute(
        text("SELECT * FROM screening_cohorts WHERE screening_cohort_id = :cid"),
        {"cid": cohort_id},
    )).mappings().first()
    if row is None:
        raise NotFoundError(f"Cohort {cohort_id} not found", cohort_id=cohort_id)
    return dict(row)


async def _get_run_or_404(db: DBSession, run_id: int) -> dict[str, Any]:
    row = (await db.execute(
        text("SELECT * FROM match_runs WHERE match_run_id = :rid"),
        {"rid": run_id},
    )).mappings().first()
    if row is None:
        raise NotFoundError(f"Match run {run_id} not found", run_id=run_id)
    return dict(row)


# ---------------------------------------------------------------------------
# POST /cohorts
# ---------------------------------------------------------------------------

@router.post(
    "/cohorts",
    status_code=status.HTTP_201_CREATED,
    summary="Create a screening cohort",
    description=(
        "Creates a new `screening_cohorts` record linked to a `trial_version_id`. "
        "Returns the created cohort."
    ),
)
async def create_cohort(
    payload: dict[str, Any],
    db: DBSession,
) -> dict[str, Any]:
    result = await db.execute(
        text(
            "INSERT INTO screening_cohorts "
            "(trial_version_id, site_id, cohort_name, cohort_status, created_by_user_id) "
            "VALUES (:trial_version_id, :site_id, :cohort_name, :cohort_status, :created_by_user_id)"
        ),
        {
            "trial_version_id": payload["trial_version_id"],
            "site_id": payload.get("site_id"),
            "cohort_name": payload["cohort_name"],
            "cohort_status": payload.get("cohort_status", "draft"),
            "created_by_user_id": payload.get("created_by_user_id"),
        },
    )
    cohort_id: int = result.lastrowid  # type: ignore[assignment]
    await db.commit()
    log.info("cohort.created", cohort_id=cohort_id)
    return await _get_cohort_or_404(db, cohort_id)


# ---------------------------------------------------------------------------
# POST /cohorts/{cohort_id}/patients
# ---------------------------------------------------------------------------

@router.post(
    "/cohorts/{cohort_id}/patients",
    status_code=status.HTTP_201_CREATED,
    summary="Add a patient to a screening cohort",
    description=(
        "Inserts into `cohort_patients`. The `patient_id` must already exist in `patients`. "
        "Duplicate (cohort_id, patient_id) pairs are rejected by DB unique key."
    ),
)
async def add_patient_to_cohort(
    cohort_id: int,
    payload: dict[str, Any],
    db: DBSession,
) -> dict[str, Any]:
    await _get_cohort_or_404(db, cohort_id)

    result = await db.execute(
        text(
            "INSERT INTO cohort_patients "
            "(screening_cohort_id, patient_id, added_by_user_id) "
            "VALUES (:cohort_id, :patient_id, :added_by_user_id)"
        ),
        {
            "cohort_id": cohort_id,
            "patient_id": payload["patient_id"],
            "added_by_user_id": payload.get("added_by_user_id"),
        },
    )
    cp_id: int = result.lastrowid  # type: ignore[assignment]
    await db.commit()
    log.info("cohort.patient.added", cohort_id=cohort_id, patient_id=payload["patient_id"])

    row = (await db.execute(
        text("SELECT * FROM cohort_patients WHERE cohort_patient_id = :cpid"),
        {"cpid": cp_id},
    )).mappings().first()
    return dict(row)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# POST /runs
# ---------------------------------------------------------------------------

@router.post(
    "/runs",
    status_code=status.HTTP_201_CREATED,
    summary="Start a match run",
    description=(
        "Creates a `match_runs` record with status='queued' and returns the "
        "`match_run_id` immediately. The actual matching work runs asynchronously."
    ),
)
async def start_match_run(
    payload: dict[str, Any],
    db: DBSession,
) -> dict[str, Any]:
    result = await db.execute(
        text(
            "INSERT INTO match_runs "
            "(screening_cohort_id, trial_version_id, model_version_id, "
            "started_by_user_id, run_status, matching_algorithm_version, configuration) "
            "VALUES (:screening_cohort_id, :trial_version_id, :model_version_id, "
            ":started_by_user_id, 'queued', :matching_algorithm_version, :configuration)"
        ),
        {
            "screening_cohort_id": payload["screening_cohort_id"],
            "trial_version_id": payload["trial_version_id"],
            "model_version_id": payload.get("model_version_id"),
            "started_by_user_id": payload.get("started_by_user_id"),
            "matching_algorithm_version": payload.get("matching_algorithm_version", "rules-v1"),
            "configuration": payload.get("configuration"),
        },
    )
    run_id: int = result.lastrowid  # type: ignore[assignment]
    await db.commit()
    log.info("match_run.queued", run_id=run_id)
    return await _get_run_or_404(db, run_id)


# ---------------------------------------------------------------------------
# GET /runs/{run_id}
# ---------------------------------------------------------------------------

@router.get(
    "/runs/{run_id}",
    status_code=status.HTTP_200_OK,
    summary="Get match run status and progress",
    description=(
        "Returns the `match_runs` record including run_status, started_at, "
        "completed_at, and a progress summary (patients processed so far)."
    ),
)
async def get_match_run(
    run_id: int,
    db: DBSession,
) -> dict[str, Any]:
    run = await _get_run_or_404(db, run_id)

    # Aggregate progress: how many patient_matches have been persisted for this run
    total_patients = (await db.execute(
        text(
            "SELECT COUNT(*) FROM cohort_patients "
            "WHERE screening_cohort_id = :cid"
        ),
        {"cid": run["screening_cohort_id"]},
    )).scalar_one()
    processed = (await db.execute(
        text("SELECT COUNT(*) FROM patient_matches WHERE match_run_id = :rid"),
        {"rid": run_id},
    )).scalar_one()

    run["progress"] = {
        "total_patients": int(total_patients or 0),
        "patients_processed": int(processed or 0),
    }
    return run


# ---------------------------------------------------------------------------
# GET /runs/{run_id}/results
# ---------------------------------------------------------------------------

@router.get(
    "/runs/{run_id}/results",
    status_code=status.HTTP_200_OK,
    summary="Get paginated patient match results for a run",
    description=(
        "Returns `patient_matches` rows for the given match run, "
        "ordered by match_score descending. Supports pagination."
    ),
)
async def list_run_results(
    run_id: int,
    db: DBSession,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    overall_status: str | None = Query(default=None, description="Filter by overall_status"),
) -> dict[str, Any]:
    await _get_run_or_404(db, run_id)

    offset = (page - 1) * page_size
    where_extra = "AND overall_status = :status" if overall_status else ""
    params: dict[str, Any] = {
        "rid": run_id,
        "limit": page_size,
        "offset": offset,
    }
    if overall_status:
        params["status"] = overall_status

    rows = (await db.execute(
        text(
            f"SELECT * FROM patient_matches WHERE match_run_id = :rid "
            f"{where_extra} ORDER BY match_score DESC LIMIT :limit OFFSET :offset"
        ),
        params,
    )).mappings().all()

    count_params: dict[str, Any] = {"rid": run_id}
    if overall_status:
        count_params["status"] = overall_status
    total_row = (await db.execute(
        text(
            f"SELECT COUNT(*) AS cnt FROM patient_matches WHERE match_run_id = :rid {where_extra}"
        ),
        count_params,
    )).mappings().first()
    total: int = int(total_row["cnt"]) if total_row else 0  # type: ignore[index]

    return {
        "run_id": run_id,
        "items": [dict(r) for r in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


# ---------------------------------------------------------------------------
# GET /runs/{run_id}/results/{patient_id}
# ---------------------------------------------------------------------------

@router.get(
    "/runs/{run_id}/results/{patient_id}",
    status_code=status.HTTP_200_OK,
    summary="Get detailed match result for a single patient",
    description=(
        "Returns the `patient_matches` row for the patient plus all associated "
        "`criterion_evaluations` and `screening_flags`."
    ),
)
async def get_patient_result(
    run_id: int,
    patient_id: int,
    db: DBSession,
) -> dict[str, Any]:
    await _get_run_or_404(db, run_id)

    match_row = (await db.execute(
        text(
            "SELECT * FROM patient_matches "
            "WHERE match_run_id = :rid AND patient_id = :pid"
        ),
        {"rid": run_id, "pid": patient_id},
    )).mappings().first()
    if match_row is None:
        raise NotFoundError(
            f"No match result for patient {patient_id} in run {run_id}",
            run_id=run_id,
            patient_id=patient_id,
        )

    match_data = dict(match_row)
    patient_match_id: int = int(match_data["patient_match_id"])

    # Criterion evaluations
    evals = (await db.execute(
        text(
            "SELECT * FROM criterion_evaluations "
            "WHERE patient_match_id = :pmid ORDER BY criterion_evaluation_id"
        ),
        {"pmid": patient_match_id},
    )).mappings().all()
    match_data["criterion_evaluations"] = [dict(e) for e in evals]

    # Screening flags
    flags = (await db.execute(
        text(
            "SELECT * FROM screening_flags "
            "WHERE patient_match_id = :pmid ORDER BY screening_flag_id"
        ),
        {"pmid": patient_match_id},
    )).mappings().all()
    match_data["screening_flags"] = [dict(f) for f in flags]

    return match_data
