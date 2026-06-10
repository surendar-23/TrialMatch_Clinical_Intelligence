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
# GET /verify
# ---------------------------------------------------------------------------

@router.get(
    "/verify",
    status_code=status.HTTP_200_OK,
    summary="Verify audit hash chain integrity",
    description=(
        "Calls `verifier.verify_chain()` which walks the `audit_events` table "
        "in sequence order and confirms every `event_hash` matches its recomputed "
        "value. Returns a chain integrity report."
    ),
)
async def verify_chain(db: DBSession) -> dict[str, Any]:
    from app.services.audit import verifier

    report = await verifier.verify_chain(db)
    log.info("audit.chain_verified", intact=report.get("intact"))
    return report


# ---------------------------------------------------------------------------
# GET /events
# ---------------------------------------------------------------------------

@router.get(
    "/events",
    status_code=status.HTTP_200_OK,
    summary="List audit events",
    description=(
        "Returns a paginated list of `audit_events`. Supports optional filtering "
        "by `action`, `entity_type`, `date_from`, and `date_to`."
    ),
)
async def list_audit_events(
    db: DBSession,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    action: str | None = Query(default=None, description="Filter by action string (exact match)"),
    entity_type: str | None = Query(default=None, description="Filter by entity_type"),
    date_from: datetime.datetime | None = Query(
        default=None, description="Filter events on or after this UTC datetime (ISO 8601)"
    ),
    date_to: datetime.datetime | None = Query(
        default=None, description="Filter events on or before this UTC datetime (ISO 8601)"
    ),
) -> dict[str, Any]:
    offset = (page - 1) * page_size

    conditions: list[str] = []
    params: dict[str, Any] = {"limit": page_size, "offset": offset}

    if action:
        conditions.append("action = :action")
        params["action"] = action
    if entity_type:
        conditions.append("entity_type = :entity_type")
        params["entity_type"] = entity_type
    if date_from:
        conditions.append("occurred_at >= :date_from")
        params["date_from"] = date_from
    if date_to:
        conditions.append("occurred_at <= :date_to")
        params["date_to"] = date_to

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    rows = (await db.execute(
        text(
            f"SELECT * FROM audit_events {where} "
            "ORDER BY audit_event_id DESC LIMIT :limit OFFSET :offset"
        ),
        params,
    )).mappings().all()

    count_params = {k: v for k, v in params.items() if k not in ("limit", "offset")}
    total_row = (await db.execute(
        text(f"SELECT COUNT(*) AS cnt FROM audit_events {where}"),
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
# GET /events/{event_id}
# ---------------------------------------------------------------------------

@router.get(
    "/events/{event_id}",
    status_code=status.HTTP_200_OK,
    summary="Get a single audit event",
    description="Returns the full `audit_events` row for the given event_id.",
)
async def get_audit_event(
    event_id: int,
    db: DBSession,
) -> dict[str, Any]:
    row = (await db.execute(
        text("SELECT * FROM audit_events WHERE audit_event_id = :eid"),
        {"eid": event_id},
    )).mappings().first()
    if row is None:
        raise NotFoundError(f"Audit event {event_id} not found", event_id=event_id)
    return dict(row)


# ---------------------------------------------------------------------------
# GET /access-logs
# ---------------------------------------------------------------------------

@router.get(
    "/access-logs",
    status_code=status.HTTP_200_OK,
    summary="List PHI access logs",
    description=(
        "Returns a paginated list of `access_logs` entries. "
        "Supports optional filtering by `patient_id`, `user_id`, and `access_type`."
    ),
)
async def list_access_logs(
    db: DBSession,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    patient_id: int | None = Query(default=None, description="Filter by patient"),
    user_id: int | None = Query(default=None, description="Filter by user"),
    access_type: str | None = Query(default=None, description="Filter by access_type"),
    date_from: datetime.datetime | None = Query(default=None, description="Earliest occurred_at (ISO 8601)"),
    date_to: datetime.datetime | None = Query(default=None, description="Latest occurred_at (ISO 8601)"),
) -> dict[str, Any]:
    offset = (page - 1) * page_size

    conditions: list[str] = []
    params: dict[str, Any] = {"limit": page_size, "offset": offset}

    if patient_id:
        conditions.append("patient_id = :patient_id")
        params["patient_id"] = patient_id
    if user_id:
        conditions.append("user_id = :user_id")
        params["user_id"] = user_id
    if access_type:
        conditions.append("access_type = :access_type")
        params["access_type"] = access_type
    if date_from:
        conditions.append("occurred_at >= :date_from")
        params["date_from"] = date_from
    if date_to:
        conditions.append("occurred_at <= :date_to")
        params["date_to"] = date_to

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    rows = (await db.execute(
        text(
            f"SELECT * FROM access_logs {where} "
            "ORDER BY access_log_id DESC LIMIT :limit OFFSET :offset"
        ),
        params,
    )).mappings().all()

    count_params = {k: v for k, v in params.items() if k not in ("limit", "offset")}
    total_row = (await db.execute(
        text(f"SELECT COUNT(*) AS cnt FROM access_logs {where}"),
        count_params,
    )).mappings().first()
    total: int = int(total_row["cnt"]) if total_row else 0  # type: ignore[index]

    return {
        "items": [dict(r) for r in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }
