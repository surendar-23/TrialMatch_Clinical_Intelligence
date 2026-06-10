from __future__ import annotations

import hashlib
import json
from datetime import datetime


def _json_canonical(value: dict | str | None) -> str:
    """Produce a JSON string that matches MySQL's JSON_EXTRACT(col, '$') output.

    MySQL returns JSON values with standard ``", "`` and ``": "`` spacing when
    selected through the aiomysql/SQLAlchemy path used by the verifier.
    When the value is NULL, MySQL's ``COALESCE(JSON_EXTRACT(col, '$'), JSON_OBJECT())``
    falls back to ``JSON_OBJECT()`` which serializes as ``{}``.

    Args:
        value: A Python dict to serialize, or ``None`` for the NULL / missing case.

    Returns:
        A compact JSON string equivalent to MySQL's representation.
    """
    if value is None:
        return "{}"
    if isinstance(value, str):
        value = json.loads(value)
    return json.dumps(value, ensure_ascii=False)


def compute_event_hash(
    actor_user_id: int | None,
    action: str,
    entity_type: str,
    entity_id: int | None,
    summary: str,
    old_values: dict | str | None,
    new_values: dict | str | None,
    metadata: dict | str | None,
    previous_hash: str | None,
    occurred_at: datetime,
) -> str:
    """Compute the SHA-256 event hash that matches ``sp_log_audit_event``.

    Replicates the MySQL expression::

        SHA2(CONCAT_WS('|',
            COALESCE(CAST(p_actor_user_id AS CHAR), ''),
            p_action,
            p_entity_type,
            COALESCE(CAST(p_entity_id AS CHAR), ''),
            p_summary,
            COALESCE(JSON_EXTRACT(p_old_values,  '$'), JSON_OBJECT()),
            COALESCE(JSON_EXTRACT(p_new_values,  '$'), JSON_OBJECT()),
            COALESCE(JSON_EXTRACT(p_metadata,    '$'), JSON_OBJECT()),
            COALESCE(v_previous_hash, ''),
            CAST(v_occurred_at AS CHAR)
        ), 256)

    ``CONCAT_WS`` with a ``'|'`` separator skips NULL tokens, but every
    component here is already coerced to a non-NULL string before joining,
    so the separator is always present between consecutive parts.

    Args:
        actor_user_id: The user who performed the action, or ``None`` for
            system/automated events.
        action: Short action code, e.g. ``"patient.create"``.
        entity_type: Name of the entity being acted upon, e.g. ``"patient"``.
        entity_id: Primary key of the entity, or ``None`` when not applicable.
        summary: Human-readable description of the event (max 700 chars).
        old_values: Previous field values for update events; ``None`` otherwise.
        new_values: New field values for create/update events; ``None`` otherwise.
        metadata: Arbitrary extra context; ``None`` when unused.
        previous_hash: ``event_hash`` of the immediately preceding audit row,
            or ``None`` for the very first event in the chain.
        occurred_at: Timestamp recorded by the stored procedure (UTC).
            Must be truncated to seconds to match MySQL's ``DATETIME`` precision.

    Returns:
        A 64-character lowercase hexadecimal SHA-256 digest.
    """
    actor_str = str(actor_user_id) if actor_user_id is not None else ""
    entity_str = str(entity_id) if entity_id is not None else ""
    old_str = _json_canonical(old_values)
    new_str = _json_canonical(new_values)
    meta_str = _json_canonical(metadata)
    prev_str = previous_hash if previous_hash is not None else ""
    # MySQL CAST(DATETIME AS CHAR) → "YYYY-MM-DD HH:MM:SS"
    ts_str = occurred_at.strftime("%Y-%m-%d %H:%M:%S")

    payload = "|".join(
        [
            actor_str,
            action,
            entity_type,
            entity_str,
            summary,
            old_str,
            new_str,
            meta_str,
            prev_str,
            ts_str,
        ]
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def verify_event_hash(event: dict) -> bool:
    """Return ``True`` if the stored ``event_hash`` matches the recomputed hash.

    The *event* dict must contain at minimum the keys that ``compute_event_hash``
    requires, mapped to Python-native types (i.e. as returned from a SQLAlchemy
    row converted with ``._asdict()`` or similar).  Unknown keys are ignored.

    Args:
        event: A dictionary representing a single ``audit_events`` row.  The
            following keys are consumed:

            * ``actor_user_id``  – ``int | None``
            * ``action``         – ``str``
            * ``entity_type``    – ``str``
            * ``entity_id``      – ``int | None``
            * ``summary``        – ``str``
            * ``old_values``     – ``dict | None``
            * ``new_values``     – ``dict | None``
            * ``metadata``       – ``dict | None``
            * ``previous_event_hash`` – ``str | None``
            * ``occurred_at``    – ``datetime``
            * ``event_hash``     – ``str``  (the stored digest to check)

    Returns:
        ``True`` when the recomputed hash equals the stored ``event_hash``,
        ``False`` otherwise (indicating tampering or data corruption).
    """
    expected = compute_event_hash(
        actor_user_id=event.get("actor_user_id"),
        action=event["action"],
        entity_type=event["entity_type"],
        entity_id=event.get("entity_id"),
        summary=event["summary"],
        old_values=event.get("old_values"),
        new_values=event.get("new_values"),
        metadata=event.get("metadata"),
        previous_hash=event.get("previous_event_hash"),
        occurred_at=event["occurred_at"],
    )
    return expected == event["event_hash"]
