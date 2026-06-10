"""Audit schemas: audit_events, electronic_signatures, access_logs,
data_snapshots."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


# ---------------------------------------------------------------------------
# AuditEvent  (append-only — no Update schema)
# ---------------------------------------------------------------------------


class AuditEventCreate(BaseModel):
    actor_user_id: int | None = Field(
        default=None,
        description="User who performed the action; None for system-generated events",
    )
    action: str = Field(
        max_length=100,
        description="Machine-readable action code, e.g. MATCH_RUN_COMPLETED",
    )
    entity_type: str = Field(
        max_length=80,
        description="Name of the affected database table or domain object",
    )
    entity_id: int | None = Field(
        default=None,
        description="Primary-key of the affected record, if applicable",
    )
    summary: str = Field(max_length=700, description="Human-readable event summary")
    old_values: dict | None = Field(
        default=None, description="JSON snapshot of the record before the change"
    )
    new_values: dict | None = Field(
        default=None, description="JSON snapshot of the record after the change"
    )
    metadata: dict | None = Field(
        default=None, description="Arbitrary additional context for this event"
    )
    request_id: str | None = Field(
        default=None, max_length=120, description="Correlation ID of the originating HTTP request"
    )
    ip_address: str | None = Field(default=None, max_length=64)
    user_agent: str | None = Field(default=None, max_length=500)
    previous_event_hash: str | None = Field(
        default=None,
        max_length=64,
        description="SHA-256 of the immediately preceding audit event for chain integrity",
    )
    event_hash: str = Field(
        max_length=64,
        description="SHA-256 hash of this event used for tamper detection",
    )
    occurred_at: datetime


class AuditEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    audit_event_id: int
    actor_user_id: int | None
    action: str
    entity_type: str
    entity_id: int | None
    summary: str
    old_values: dict | None
    new_values: dict | None
    metadata: dict | None
    request_id: str | None
    ip_address: str | None
    user_agent: str | None
    previous_event_hash: str | None
    event_hash: str
    occurred_at: datetime


# ---------------------------------------------------------------------------
# ElectronicSignature  (append-only — no Update schema)
# ---------------------------------------------------------------------------

SignatureMeaning = Literal["reviewed", "approved", "rejected", "certified", "attested"]


class ElectronicSignatureCreate(BaseModel):
    audit_event_id: int
    user_id: int
    signature_meaning: SignatureMeaning
    signature_reason: str = Field(
        max_length=700, description="Human-readable reason for signing"
    )
    signature_hash: str = Field(
        max_length=64,
        description="SHA-256 of the signed content; used for non-repudiation",
    )
    signed_at: datetime


class ElectronicSignatureRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    electronic_signature_id: int
    audit_event_id: int
    user_id: int
    signature_meaning: str
    signature_reason: str
    signature_hash: str
    signed_at: datetime


# ---------------------------------------------------------------------------
# AccessLog  (append-only — no Update schema)
# ---------------------------------------------------------------------------

AccessType = Literal[
    "view",
    "search",
    "export",
    "download",
    "api_read",
    "api_write",
    "login",
    "logout",
    "other",
]


class AccessLogCreate(BaseModel):
    user_id: int | None = None
    patient_id: int | None = Field(
        default=None, description="Patient whose record was accessed, if applicable"
    )
    trial_id: int | None = Field(
        default=None, description="Trial whose record was accessed, if applicable"
    )
    access_type: AccessType
    access_reason: str | None = Field(
        default=None,
        max_length=500,
        description="Free-text reason for access; required for PHI access",
    )
    request_id: str | None = Field(default=None, max_length=120)
    ip_address: str | None = Field(default=None, max_length=64)
    user_agent: str | None = Field(default=None, max_length=500)
    occurred_at: datetime


class AccessLogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    access_log_id: int
    user_id: int | None
    patient_id: int | None
    trial_id: int | None
    access_type: str
    access_reason: str | None
    request_id: str | None
    ip_address: str | None
    user_agent: str | None
    occurred_at: datetime


# ---------------------------------------------------------------------------
# DataSnapshot  (append-only — no Update schema)
# ---------------------------------------------------------------------------

SnapshotScope = Literal[
    "match_run",
    "patient_match",
    "criterion_evaluation",
    "patient_record",
    "trial_version",
]


class DataSnapshotCreate(BaseModel):
    match_run_id: int | None = None
    patient_match_id: int | None = None
    snapshot_scope: SnapshotScope
    snapshot_payload: dict = Field(
        description="Complete JSON payload captured at snapshot time"
    )
    snapshot_hash: str = Field(
        max_length=64, description="SHA-256 of snapshot_payload for integrity checks"
    )
    created_by_user_id: int | None = None


class DataSnapshotRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    data_snapshot_id: int
    match_run_id: int | None
    patient_match_id: int | None
    snapshot_scope: str
    snapshot_payload: dict
    snapshot_hash: str
    created_by_user_id: int | None
    created_at: datetime
