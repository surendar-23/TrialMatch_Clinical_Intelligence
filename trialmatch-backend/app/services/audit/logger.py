from __future__ import annotations

import json
from typing import Literal

import structlog
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

log = structlog.get_logger()

ActorType = Literal["user", "system", "api", "worker"]


async def record_event(
    db: AsyncSession,
    actor_user_id: int | None,
    actor_type: ActorType,
    action: str,
    entity_type: str,
    entity_id: int | None,
    summary: str,
    old_values: dict | None = None,
    new_values: dict | None = None,
    reason: str | None = None,
    metadata: dict | None = None,
    request_id: str | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> int:
    """Insert a new audit event by calling the ``sp_log_audit_event`` stored procedure.

    The stored procedure atomically fetches the last ``event_hash``, computes a
    chained SHA-256 digest, and inserts the row into ``audit_events``.  Because
    the table has append-only triggers, no UPDATE or DELETE can corrupt the chain.

    ``reason`` is folded into *metadata* under the key ``"reason"`` so callers
    can record a human justification without a separate column.

    No PHI (Protected Health Information) is written to the structured log —
    only non-identifying correlation fields are emitted.

    Args:
        db: An active async SQLAlchemy session bound to the MySQL database.
        actor_user_id: Primary key of the acting user, or ``None`` for
            system/automated events.
        actor_type: Broad category of the actor: ``"user"``, ``"system"``,
            ``"api"``, or ``"worker"``.
        action: Short dot-separated action code, e.g. ``"patient.create"`` or
            ``"match_run.complete"``.  Max 100 characters.
        entity_type: Name of the primary entity, e.g. ``"patient"`` or
            ``"trial"``.  Max 80 characters.
        entity_id: Primary key of the entity record, or ``None``.
        summary: Human-readable description of the event.  Max 700 characters.
        old_values: Snapshot of fields *before* the change (update events).
        new_values: Snapshot of fields *after* the change (create/update events).
        reason: Optional free-text justification recorded under
            ``metadata["reason"]``.
        metadata: Arbitrary extra context that is safe to store (no PHI).
        request_id: Correlation ID from the HTTP request, if available.
        ip_address: Originating IP address (IPv4 or IPv6).  Max 64 characters.
        user_agent: HTTP ``User-Agent`` header value.  Max 500 characters.

    Returns:
        The ``audit_event_id`` (BIGINT) of the newly inserted row.

    Raises:
        sqlalchemy.exc.SQLAlchemyError: Propagated on any database failure.
    """
    # Merge reason into metadata
    effective_metadata: dict | None = metadata
    if reason is not None:
        effective_metadata = dict(metadata) if metadata else {}
        effective_metadata["reason"] = reason
    if actor_type != "user":
        if effective_metadata is None:
            effective_metadata = {}
        effective_metadata.setdefault("actor_type", actor_type)

    # Serialize JSON columns to strings for the CALL parameters
    old_json: str | None = json.dumps(old_values, separators=(",", ":")) if old_values is not None else None
    new_json: str | None = json.dumps(new_values, separators=(",", ":")) if new_values is not None else None
    meta_json: str | None = (
        json.dumps(effective_metadata, separators=(",", ":")) if effective_metadata is not None else None
    )

    stmt = text(
        "CALL sp_log_audit_event("
        "  :actor_user_id,"
        "  :action,"
        "  :entity_type,"
        "  :entity_id,"
        "  :summary,"
        "  :old_values,"
        "  :new_values,"
        "  :metadata,"
        "  :request_id,"
        "  :ip_address,"
        "  :user_agent"
        ")"
    )

    await db.execute(
        stmt,
        {
            "actor_user_id": actor_user_id,
            "action": action,
            "entity_type": entity_type,
            "entity_id": entity_id,
            "summary": summary,
            "old_values": old_json,
            "new_values": new_json,
            "metadata": meta_json,
            "request_id": request_id,
            "ip_address": ip_address,
            "user_agent": user_agent,
        },
    )

    # Retrieve the last inserted ID within the same connection
    result = await db.execute(text("SELECT LAST_INSERT_ID()"))
    audit_event_id: int = result.scalar_one()

    log.info(
        "audit_event_recorded",
        audit_event_id=audit_event_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        actor_type=actor_type,
        request_id=request_id,
    )

    return audit_event_id
