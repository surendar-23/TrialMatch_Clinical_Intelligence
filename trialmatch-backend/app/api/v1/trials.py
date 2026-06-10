from __future__ import annotations

from typing import Any

import structlog
from fastapi import APIRouter, Query, status
from sqlalchemy import text

from app.api.deps import DBSession
from app.core.exceptions import NotFoundError
from app.schemas.trials import (
    TrialCreate,
    TrialVersionCreate,
    TrialRead,
    TrialVersionRead,
    EligibilityCriterionRead,
)
from pydantic import BaseModel
from typing import Literal

log = structlog.get_logger()

router = APIRouter()


# ---------------------------------------------------------------------------
# Additional request schemas not in schemas/trials.py
# ---------------------------------------------------------------------------

TrialStatus = Literal[
    "draft", "recruiting", "active_not_recruiting", "completed", "terminated", "unknown"
]


class TrialCreateRequest(BaseModel):
    """Wraps trial fields + optional initial version fields."""
    trial: TrialCreate
    version: TrialVersionCreate | None = None


class TrialStatusPatch(BaseModel):
    trial_status: TrialStatus


class ParseRequest(BaseModel):
    """Optional body for the parse endpoint."""
    trial_document_id: int | None = None
    model_version_id: int | None = None
    audit_actor_user_id: int | None = None


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------

async def _get_trial_or_404(db: DBSession, trial_id: int) -> dict[str, Any]:
    row = (await db.execute(
        text("SELECT * FROM trials WHERE trial_id = :tid"),
        {"tid": trial_id},
    )).mappings().first()
    if row is None:
        raise NotFoundError(f"Trial {trial_id} not found", trial_id=trial_id)
    return dict(row)


async def _latest_version(db: DBSession, trial_id: int) -> dict[str, Any] | None:
    row = (await db.execute(
        text(
            "SELECT * FROM trial_versions WHERE trial_id = :tid "
            "ORDER BY trial_version_id DESC LIMIT 1"
        ),
        {"tid": trial_id},
    )).mappings().first()
    return dict(row) if row else None


# ---------------------------------------------------------------------------
# POST /
# ---------------------------------------------------------------------------

@router.post(
    "/",
    status_code=status.HTTP_201_CREATED,
    summary="Create a clinical trial",
    description=(
        "Inserts a new row into `trials` and a corresponding initial row in "
        "`trial_versions` (defaults to version_label='v1'). "
        "Returns the composite trial + latest_version record."
    ),
)
async def create_trial(
    payload: TrialCreateRequest,
    db: DBSession,
) -> dict[str, Any]:
    trial_data = payload.trial.model_dump()
    result = await db.execute(
        text(
            "INSERT INTO trials "
            "(owning_organization_id, registry_source, registry_id, trial_title, "
            "phase, therapeutic_area, trial_status) "
            "VALUES (:owning_organization_id, :registry_source, :registry_id, "
            ":trial_title, :phase, :therapeutic_area, :trial_status)"
        ),
        trial_data,
    )
    trial_id: int = result.lastrowid  # type: ignore[assignment]

    # Build version row
    if payload.version:
        version_data = payload.version.model_dump()
        version_data["trial_id"] = trial_id
    else:
        version_data = {
            "trial_id": trial_id,
            "version_label": "v1",
            "protocol_number": None,
            "protocol_date": None,
            "version_status": "draft",
            "source_hash": None,
            "created_by_user_id": None,
        }

    await db.execute(
        text(
            "INSERT INTO trial_versions "
            "(trial_id, version_label, protocol_number, protocol_date, "
            "version_status, source_hash, created_by_user_id) "
            "VALUES (:trial_id, :version_label, :protocol_number, :protocol_date, "
            ":version_status, :source_hash, :created_by_user_id)"
        ),
        version_data,
    )
    await db.commit()

    log.info("trial.created", trial_id=trial_id)
    trial = await _get_trial_or_404(db, trial_id)
    trial["latest_version"] = await _latest_version(db, trial_id)
    return trial


# ---------------------------------------------------------------------------
# GET /
# ---------------------------------------------------------------------------

@router.get(
    "/",
    status_code=status.HTTP_200_OK,
    summary="List clinical trials",
    description=(
        "Returns a paginated list of trials. "
        "Optionally filter by `trial_status` query parameter."
    ),
)
async def list_trials(
    db: DBSession,
    page: int = Query(default=1, ge=1, description="1-based page number"),
    page_size: int = Query(default=20, ge=1, le=200, description="Items per page"),
    trial_status: str | None = Query(default=None, description="Filter by trial_status enum value"),
) -> dict[str, Any]:
    offset = (page - 1) * page_size
    where = "WHERE trial_status = :trial_status" if trial_status else ""
    params: dict[str, Any] = {"limit": page_size, "offset": offset}
    if trial_status:
        params["trial_status"] = trial_status

    rows = (await db.execute(
        text(
            f"SELECT * FROM trials {where} "
            "ORDER BY trial_id DESC LIMIT :limit OFFSET :offset"
        ),
        params,
    )).mappings().all()

    count_params = {"trial_status": trial_status} if trial_status else {}
    total_row = (await db.execute(
        text(f"SELECT COUNT(*) AS cnt FROM trials {where}"),
        count_params,
    )).mappings().first()
    total: int = int(total_row["cnt"]) if total_row else 0  # type: ignore[index]

    return {
        "items": [dict(r) for r in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


# ---------------------------------------------------------------------------
# GET /{trial_id}
# ---------------------------------------------------------------------------

@router.get(
    "/{trial_id}",
    status_code=status.HTTP_200_OK,
    summary="Get a trial with its latest version",
    description=(
        "Returns the `trials` row plus the most-recently created "
        "`trial_versions` row as `latest_version`."
    ),
)
async def get_trial(
    trial_id: int,
    db: DBSession,
) -> dict[str, Any]:
    trial = await _get_trial_or_404(db, trial_id)
    trial["latest_version"] = await _latest_version(db, trial_id)
    return trial


# ---------------------------------------------------------------------------
# PATCH /{trial_id}
# ---------------------------------------------------------------------------

@router.patch(
    "/{trial_id}",
    status_code=status.HTTP_200_OK,
    summary="Update trial status",
    description=(
        "Updates the `trial_status` column of the specified trial to the "
        "provided value. Returns the full updated record."
    ),
)
async def update_trial_status(
    trial_id: int,
    payload: TrialStatusPatch,
    db: DBSession,
) -> dict[str, Any]:
    await _get_trial_or_404(db, trial_id)
    await db.execute(
        text("UPDATE trials SET trial_status = :status WHERE trial_id = :tid"),
        {"status": payload.trial_status, "tid": trial_id},
    )
    await db.commit()
    log.info("trial.status_updated", trial_id=trial_id, new_status=payload.trial_status)
    trial = await _get_trial_or_404(db, trial_id)
    trial["latest_version"] = await _latest_version(db, trial_id)
    return trial


# ---------------------------------------------------------------------------
# POST /{trial_id}/parse
# ---------------------------------------------------------------------------

@router.post(
    "/{trial_id}/parse",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Trigger NLP parsing of trial eligibility criteria",
    description=(
        "Dispatches `criteria_parser.parse_trial_criteria()` for the latest "
        "`trial_version_id`. Accepts an optional JSON body to specify "
        "`trial_document_id`, `model_version_id`, and `audit_actor_user_id`. "
        "Returns immediately with the list of parsed criterion dicts."
    ),
)
async def parse_trial(
    trial_id: int,
    db: DBSession,
    payload: ParseRequest | None = None,
) -> dict[str, Any]:
    from app.services.nlp import criteria_parser

    await _get_trial_or_404(db, trial_id)
    version = await _latest_version(db, trial_id)
    if version is None:
        raise NotFoundError(
            f"No trial_version found for trial {trial_id}. Create a version first.",
            trial_id=trial_id,
        )

    body = payload or ParseRequest()

    # Resolve trial_document_id — use provided value or look up latest document
    trial_document_id = body.trial_document_id
    if trial_document_id is None:
        doc_row = (await db.execute(
            text(
                "SELECT trial_document_id FROM trial_documents "
                "WHERE trial_version_id = :tvid ORDER BY trial_document_id DESC LIMIT 1"
            ),
            {"tvid": int(version["trial_version_id"])},
        )).mappings().first()
        if doc_row is None:
            raise NotFoundError(
                f"No trial_documents found for trial_version_id "
                f"{version['trial_version_id']}. Upload a document first.",
                trial_id=trial_id,
            )
        trial_document_id = int(doc_row["trial_document_id"])

    # Resolve model_version_id — use provided value or pick active criteria_parser model
    model_version_id = body.model_version_id
    if model_version_id is None:
        mv_row = (await db.execute(
            text(
                "SELECT model_version_id FROM model_versions "
                "WHERE task_type = 'criteria_parser' AND is_active = 1 "
                "ORDER BY model_version_id DESC LIMIT 1"
            ),
        )).mappings().first()
        if mv_row is None:
            raise NotFoundError(
                "No active criteria_parser model_version found. "
                "Insert a model_versions row first.",
            )
        model_version_id = int(mv_row["model_version_id"])

    parsed_criteria = await criteria_parser.parse_trial_criteria(
        db=db,
        trial_version_id=int(version["trial_version_id"]),
        trial_document_id=trial_document_id,
        model_version_id=model_version_id,
        audit_actor_user_id=body.audit_actor_user_id,
    )
    log.info(
        "trial.parse_triggered",
        trial_id=trial_id,
        trial_version_id=version["trial_version_id"],
        criteria_parsed=len(parsed_criteria),
    )
    return {
        "trial_id": trial_id,
        "trial_version_id": int(version["trial_version_id"]),
        "trial_document_id": trial_document_id,
        "model_version_id": model_version_id,
        "criteria_parsed": len(parsed_criteria),
        "criteria": parsed_criteria,
    }


# ---------------------------------------------------------------------------
# GET /{trial_id}/criteria
# ---------------------------------------------------------------------------

@router.get(
    "/{trial_id}/criteria",
    status_code=status.HTTP_200_OK,
    summary="List eligibility criteria for the latest trial version",
    description=(
        "Returns all `eligibility_criteria` rows for the most-recent "
        "`trial_version_id`, ordered by `criterion_order`. Paginated."
    ),
)
async def list_trial_criteria(
    trial_id: int,
    db: DBSession,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    await _get_trial_or_404(db, trial_id)
    version = await _latest_version(db, trial_id)
    if version is None:
        return {"trial_version_id": None, "items": [], "total": 0, "page": page, "page_size": page_size}

    tv_id = int(version["trial_version_id"])
    offset = (page - 1) * page_size

    rows = (await db.execute(
        text(
            "SELECT * FROM eligibility_criteria WHERE trial_version_id = :tvid "
            "ORDER BY criterion_order ASC LIMIT :limit OFFSET :offset"
        ),
        {"tvid": tv_id, "limit": page_size, "offset": offset},
    )).mappings().all()

    total_row = (await db.execute(
        text("SELECT COUNT(*) AS cnt FROM eligibility_criteria WHERE trial_version_id = :tvid"),
        {"tvid": tv_id},
    )).mappings().first()
    total: int = int(total_row["cnt"]) if total_row else 0  # type: ignore[index]

    return {
        "trial_version_id": tv_id,
        "items": [dict(r) for r in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }
