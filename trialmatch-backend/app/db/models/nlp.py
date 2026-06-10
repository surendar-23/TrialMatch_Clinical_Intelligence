"""NLP parser / model metadata ORM models: model_versions, parser_runs, parser_outputs."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import BigInteger, ForeignKey, String, Text, DATETIME, Numeric, JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class ModelVersion(Base):
    """Versioned AI/NLP model configuration used for criteria parsing or patient matching."""

    __tablename__ = "model_versions"

    model_version_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    provider: Mapped[str] = mapped_column(String(80), nullable=False)
    model_name: Mapped[str] = mapped_column(String(160), nullable=False)
    model_version_label: Mapped[str] = mapped_column(String(160), nullable=False)
    task_type: Mapped[str] = mapped_column(String(40), nullable=False)
    prompt_version: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    configuration: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    is_active: Mapped[bool] = mapped_column(BigInteger, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)

    # relationships
    parser_runs: Mapped[list["ParserRun"]] = relationship("ParserRun", back_populates="model_version", lazy="select")


class ParserRun(Base):
    """Execution record for an NLP parser job against a trial version or document."""

    __tablename__ = "parser_runs"

    parser_run_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    trial_version_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("trial_versions.trial_version_id"), nullable=False)
    trial_document_id: Mapped[Optional[int]] = mapped_column(
        BigInteger, ForeignKey("trial_documents.trial_document_id"), nullable=True
    )
    model_version_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("model_versions.model_version_id"), nullable=False)
    started_by_user_id: Mapped[Optional[int]] = mapped_column(BigInteger, ForeignKey("users.user_id"), nullable=True)
    run_status: Mapped[str] = mapped_column(String(20), nullable=False, default="queued")
    started_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DATETIME, nullable=True)
    input_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)

    # relationships
    model_version: Mapped["ModelVersion"] = relationship("ModelVersion", back_populates="parser_runs", lazy="select")
    outputs: Mapped[list["ParserOutput"]] = relationship("ParserOutput", back_populates="parser_run", lazy="select")


class ParserOutput(Base):
    """Raw and normalized output emitted by a single parser run for a criterion or rule."""

    __tablename__ = "parser_outputs"

    parser_output_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    parser_run_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("parser_runs.parser_run_id"), nullable=False)
    eligibility_criterion_id: Mapped[Optional[int]] = mapped_column(
        BigInteger, ForeignKey("eligibility_criteria.eligibility_criterion_id"), nullable=True
    )
    criterion_rule_id: Mapped[Optional[int]] = mapped_column(
        BigInteger, ForeignKey("criterion_rules.criterion_rule_id"), nullable=True
    )
    raw_output: Mapped[dict] = mapped_column(JSON, nullable=False)
    normalized_output: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    confidence_score: Mapped[Decimal] = mapped_column(Numeric(5, 4), nullable=False, default=Decimal("1.0000"))
    created_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)

    # relationships
    parser_run: Mapped["ParserRun"] = relationship("ParserRun", back_populates="outputs", lazy="select")
