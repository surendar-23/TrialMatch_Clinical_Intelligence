from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import structlog
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.audit.signer import compute_event_hash

log = structlog.get_logger()

# Number of rows to load per database round-trip when walking the chain.
_BATCH_SIZE = 500


async def verify_chain(db: AsyncSession) -> dict[str, Any]:
    """Walk every ``audit_events`` row and verify the SHA-256 hash chain.

    Rows are fetched in ascending ``audit_event_id`` order (the insertion
    order guaranteed by the stored procedure).  For each row the function:

    1. Recomputes ``event_hash`` via :func:`~app.services.audit.signer.compute_event_hash`.
    2. Confirms the recomputed hash equals the stored ``event_hash``.
    3. Confirms the row's ``previous_event_hash`` matches the *previous* row's
       stored ``event_hash`` (or is ``None`` for the very first row).

    Processing stops at the first broken link to avoid misleading counts.

    Args:
        db: An active async SQLAlchemy session bound to the MySQL database.

    Returns:
        A dictionary with the following keys:

        * ``"total_events"``        – ``int``  Total rows examined before stopping.
        * ``"chain_valid"``         – ``bool`` ``True`` only when every row passes.
        * ``"first_broken_event_id"`` – ``int | None`` PK of first failing row,
          or ``None`` when the chain is intact.
        * ``"checked_at"``          – ``str`` ISO-8601 UTC timestamp of this run.
    """
    checked_at = datetime.now(tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    query = text(
        "SELECT"
        "  audit_event_id,"
        "  actor_user_id,"
        "  action,"
        "  entity_type,"
        "  entity_id,"
        "  summary,"
        "  old_values,"
        "  new_values,"
        "  metadata,"
        "  previous_event_hash,"
        "  event_hash,"
        "  occurred_at "
        "FROM audit_events "
        "ORDER BY audit_event_id ASC"
    )

    result = await db.execute(query)
    rows = result.mappings().all()

    total_events = len(rows)
    chain_valid = True
    first_broken_event_id: int | None = None
    prev_stored_hash: str | None = None

    for row in rows:
        event_id: int = row["audit_event_id"]
        occurred_at: datetime = row["occurred_at"]

        # Recompute the hash for this row
        recomputed = compute_event_hash(
            actor_user_id=row["actor_user_id"],
            action=row["action"],
            entity_type=row["entity_type"],
            entity_id=row["entity_id"],
            summary=row["summary"],
            old_values=row["old_values"],
            new_values=row["new_values"],
            metadata=row["metadata"],
            previous_hash=row["previous_event_hash"],
            occurred_at=occurred_at,
        )

        stored_hash: str = row["event_hash"]

        # Check 1: stored hash matches recomputed hash
        if recomputed != stored_hash:
            log.warning(
                "audit_chain_hash_mismatch",
                audit_event_id=event_id,
                stored_hash=stored_hash,
                recomputed_hash=recomputed,
            )
            chain_valid = False
            first_broken_event_id = event_id
            break

        # Check 2: previous_event_hash links correctly to the prior row
        stored_prev: str | None = row["previous_event_hash"]
        if stored_prev != prev_stored_hash:
            log.warning(
                "audit_chain_link_mismatch",
                audit_event_id=event_id,
                expected_previous_hash=prev_stored_hash,
                stored_previous_hash=stored_prev,
            )
            chain_valid = False
            first_broken_event_id = event_id
            break

        prev_stored_hash = stored_hash

    log.info(
        "audit_chain_verified",
        total_events=total_events,
        chain_valid=chain_valid,
        first_broken_event_id=first_broken_event_id,
        checked_at=checked_at,
    )

    return {
        "total_events": total_events,
        "chain_valid": chain_valid,
        "first_broken_event_id": first_broken_event_id,
        "checked_at": checked_at,
    }
