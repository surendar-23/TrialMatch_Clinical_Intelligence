"""Compliance / audit ORM models: audit_events, electronic_signatures, data_snapshots, access_logs."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import BigInteger, ForeignKey, String, DATETIME, JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class AuditEvent(Base):
    """Immutable append-only event log entry for regulatory compliance (21 CFR Part 11)."""

    __tablename__ = "audit_events"

    audit_event_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    actor_user_id: Mapped[Optional[int]] = mapped_column(BigInteger, ForeignKey("users.user_id"), nullable=True)
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(80), nullable=False)
    entity_id: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    summary: Mapped[str] = mapped_column(String(700), nullable=False)
    old_values: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    new_values: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    metadata: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    request_id: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    ip_address: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    user_agent: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    previous_event_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    event_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)

    # relationships
    electronic_signatures: Mapped[list["ElectronicSignature"]] = relationship(
        "ElectronicSignature", back_populates="audit_event", lazy="select"
    )


class ElectronicSignature(Base):
    """Electronic signature attached to an audit event for 21 CFR Part 11 compliance."""

    __tablename__ = "electronic_signatures"

    electronic_signature_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    audit_event_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("audit_events.audit_event_id"), nullable=False)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.user_id"), nullable=False)
    signature_meaning: Mapped[str] = mapped_column(String(20), nullable=False)
    signature_reason: Mapped[str] = mapped_column(String(700), nullable=False)
    signature_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    signed_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)

    # relationships
    audit_event: Mapped["AuditEvent"] = relationship("AuditEvent", back_populates="electronic_signatures", lazy="select")


class DataSnapshot(Base):
    """Point-in-time JSON snapshot of a match run, patient match, or trial version for audit trails."""

    __tablename__ = "data_snapshots"

    data_snapshot_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    match_run_id: Mapped[Optional[int]] = mapped_column(BigInteger, ForeignKey("match_runs.match_run_id"), nullable=True)
    patient_match_id: Mapped[Optional[int]] = mapped_column(
        BigInteger, ForeignKey("patient_matches.patient_match_id"), nullable=True
    )
    snapshot_scope: Mapped[str] = mapped_column(String(30), nullable=False)
    snapshot_payload: Mapped[dict] = mapped_column(JSON, nullable=False)
    snapshot_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by_user_id: Mapped[Optional[int]] = mapped_column(BigInteger, ForeignKey("users.user_id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)


class AccessLog(Base):
    """Access log recording every view, search, export, or API call against patient or trial data."""

    __tablename__ = "access_logs"

    access_log_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[Optional[int]] = mapped_column(BigInteger, ForeignKey("users.user_id"), nullable=True)
    patient_id: Mapped[Optional[int]] = mapped_column(BigInteger, ForeignKey("patients.patient_id"), nullable=True)
    trial_id: Mapped[Optional[int]] = mapped_column(BigInteger, ForeignKey("trials.trial_id"), nullable=True)
    access_type: Mapped[str] = mapped_column(String(20), nullable=False)
    access_reason: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    request_id: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    ip_address: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    user_agent: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)
