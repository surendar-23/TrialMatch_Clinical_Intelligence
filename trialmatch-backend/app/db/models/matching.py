"""Screening / matching workflow ORM models: screening_cohorts, cohort_patients, match_runs,
patient_matches, criterion_evaluations, evidence_links, missing_data_items, screening_flags,
review_tasks, reviewer_decisions, patient_consents."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import BigInteger, ForeignKey, String, Text, DATETIME, Numeric, Integer, JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class ScreeningCohort(Base):
    """Named group of patients assembled for screening against a trial version."""

    __tablename__ = "screening_cohorts"

    screening_cohort_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    trial_version_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("trial_versions.trial_version_id"), nullable=False)
    site_id: Mapped[Optional[int]] = mapped_column(BigInteger, ForeignKey("sites.site_id"), nullable=True)
    cohort_name: Mapped[str] = mapped_column(String(180), nullable=False)
    cohort_status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    created_by_user_id: Mapped[Optional[int]] = mapped_column(BigInteger, ForeignKey("users.user_id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)

    # relationships
    cohort_patients: Mapped[list["CohortPatient"]] = relationship(
        "CohortPatient", back_populates="screening_cohort", lazy="select"
    )
    match_runs: Mapped[list["MatchRun"]] = relationship("MatchRun", back_populates="screening_cohort", lazy="select")


class CohortPatient(Base):
    """Link between a screening cohort and a patient added to it."""

    __tablename__ = "cohort_patients"

    cohort_patient_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    screening_cohort_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("screening_cohorts.screening_cohort_id"), nullable=False
    )
    patient_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("patients.patient_id"), nullable=False)
    added_by_user_id: Mapped[Optional[int]] = mapped_column(BigInteger, ForeignKey("users.user_id"), nullable=True)
    added_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)

    # relationships
    screening_cohort: Mapped["ScreeningCohort"] = relationship(
        "ScreeningCohort", back_populates="cohort_patients", lazy="select"
    )


class MatchRun(Base):
    """Execution record for a matching job that evaluates a cohort against a trial version."""

    __tablename__ = "match_runs"

    match_run_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    screening_cohort_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("screening_cohorts.screening_cohort_id"), nullable=False
    )
    trial_version_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("trial_versions.trial_version_id"), nullable=False)
    model_version_id: Mapped[Optional[int]] = mapped_column(BigInteger, ForeignKey("model_versions.model_version_id"), nullable=True)
    started_by_user_id: Mapped[Optional[int]] = mapped_column(BigInteger, ForeignKey("users.user_id"), nullable=True)
    run_status: Mapped[str] = mapped_column(String(20), nullable=False, default="queued")
    started_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DATETIME, nullable=True)
    matching_algorithm_version: Mapped[str] = mapped_column(String(120), nullable=False, default="rules-v1")
    configuration: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # relationships
    screening_cohort: Mapped["ScreeningCohort"] = relationship(
        "ScreeningCohort", back_populates="match_runs", lazy="select"
    )
    patient_matches: Mapped[list["PatientMatch"]] = relationship("PatientMatch", back_populates="match_run", lazy="select")


class PatientMatch(Base):
    """Aggregate match result for a single patient within a match run."""

    __tablename__ = "patient_matches"

    patient_match_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    match_run_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("match_runs.match_run_id"), nullable=False)
    patient_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("patients.patient_id"), nullable=False)
    overall_status: Mapped[str] = mapped_column(String(20), nullable=False, default="needs_review")
    match_score: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=Decimal("0.00"))
    inclusion_pass_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    inclusion_total_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    exclusion_hit_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    missing_data_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    plain_language_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)

    # relationships
    match_run: Mapped["MatchRun"] = relationship("MatchRun", back_populates="patient_matches", lazy="select")
    criterion_evaluations: Mapped[list["CriterionEvaluation"]] = relationship(
        "CriterionEvaluation", back_populates="patient_match", lazy="select"
    )
    missing_data_items: Mapped[list["MissingDataItem"]] = relationship(
        "MissingDataItem", back_populates="patient_match", lazy="select"
    )
    screening_flags: Mapped[list["ScreeningFlag"]] = relationship(
        "ScreeningFlag", back_populates="patient_match", lazy="select"
    )
    review_tasks: Mapped[list["ReviewTask"]] = relationship("ReviewTask", back_populates="patient_match", lazy="select")
    reviewer_decisions: Mapped[list["ReviewerDecision"]] = relationship(
        "ReviewerDecision", back_populates="patient_match", lazy="select"
    )


class CriterionEvaluation(Base):
    """Per-rule evaluation result for a patient within a match run."""

    __tablename__ = "criterion_evaluations"

    criterion_evaluation_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    patient_match_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("patient_matches.patient_match_id"), nullable=False)
    criterion_rule_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("criterion_rules.criterion_rule_id"), nullable=False)
    evaluation_result: Mapped[str] = mapped_column(String(20), nullable=False, default="unknown")
    confidence_score: Mapped[Decimal] = mapped_column(Numeric(5, 4), nullable=False, default=Decimal("1.0000"))
    evidence_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    computed_value_number: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 6), nullable=True)
    computed_value_text: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    computed_unit: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    evaluated_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)

    # relationships
    patient_match: Mapped["PatientMatch"] = relationship("PatientMatch", back_populates="criterion_evaluations", lazy="select")
    evidence_links: Mapped[list["EvidenceLink"]] = relationship(
        "EvidenceLink", back_populates="criterion_evaluation", lazy="select"
    )
    screening_flags: Mapped[list["ScreeningFlag"]] = relationship(
        "ScreeningFlag", back_populates="criterion_evaluation", lazy="select"
    )
    reviewer_decisions: Mapped[list["ReviewerDecision"]] = relationship(
        "ReviewerDecision", back_populates="criterion_evaluation", lazy="select"
    )


class EvidenceLink(Base):
    """Pointer from a criterion evaluation to a source clinical record that supports or contradicts it."""

    __tablename__ = "evidence_links"

    evidence_link_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    criterion_evaluation_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("criterion_evaluations.criterion_evaluation_id"), nullable=False
    )
    source_table: Mapped[str] = mapped_column(String(40), nullable=False)
    source_record_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    evidence_role: Mapped[str] = mapped_column(String(20), nullable=False, default="supports")
    evidence_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)

    # relationships
    criterion_evaluation: Mapped["CriterionEvaluation"] = relationship(
        "CriterionEvaluation", back_populates="evidence_links", lazy="select"
    )


class MissingDataItem(Base):
    """Record of data that was needed to evaluate a criterion rule but was absent."""

    __tablename__ = "missing_data_items"

    missing_data_item_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    patient_match_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("patient_matches.patient_match_id"), nullable=False)
    criterion_rule_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("criterion_rules.criterion_rule_id"), nullable=False)
    missing_data_type: Mapped[str] = mapped_column(String(20), nullable=False, default="other")
    description: Mapped[str] = mapped_column(String(700), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="open")
    resolved_by_user_id: Mapped[Optional[int]] = mapped_column(BigInteger, ForeignKey("users.user_id"), nullable=True)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DATETIME, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)

    # relationships
    patient_match: Mapped["PatientMatch"] = relationship("PatientMatch", back_populates="missing_data_items", lazy="select")


class ScreeningFlag(Base):
    """Alert or warning raised during screening for a patient match or criterion evaluation."""

    __tablename__ = "screening_flags"

    screening_flag_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    patient_match_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("patient_matches.patient_match_id"), nullable=False)
    criterion_evaluation_id: Mapped[Optional[int]] = mapped_column(
        BigInteger, ForeignKey("criterion_evaluations.criterion_evaluation_id"), nullable=True
    )
    flag_category: Mapped[str] = mapped_column(String(30), nullable=False, default="other")
    severity: Mapped[str] = mapped_column(String(10), nullable=False, default="warning")
    flag_text: Mapped[str] = mapped_column(String(800), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="open")
    created_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)
    resolved_by_user_id: Mapped[Optional[int]] = mapped_column(BigInteger, ForeignKey("users.user_id"), nullable=True)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DATETIME, nullable=True)

    # relationships
    patient_match: Mapped["PatientMatch"] = relationship("PatientMatch", back_populates="screening_flags", lazy="select")
    criterion_evaluation: Mapped[Optional["CriterionEvaluation"]] = relationship(
        "CriterionEvaluation", back_populates="screening_flags", lazy="select"
    )


class ReviewTask(Base):
    """Task assigned to a reviewer to manually assess a patient match."""

    __tablename__ = "review_tasks"

    review_task_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    patient_match_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("patient_matches.patient_match_id"), nullable=False)
    assigned_to_user_id: Mapped[Optional[int]] = mapped_column(BigInteger, ForeignKey("users.user_id"), nullable=True)
    assigned_by_user_id: Mapped[Optional[int]] = mapped_column(BigInteger, ForeignKey("users.user_id"), nullable=True)
    task_status: Mapped[str] = mapped_column(String(20), nullable=False, default="open")
    priority: Mapped[str] = mapped_column(String(10), nullable=False, default="normal")
    due_at: Mapped[Optional[datetime]] = mapped_column(DATETIME, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DATETIME, nullable=True)

    # relationships
    patient_match: Mapped["PatientMatch"] = relationship("PatientMatch", back_populates="review_tasks", lazy="select")
    assigned_to: Mapped[Optional["User"]] = relationship(  # type: ignore[name-defined]
        "User", foreign_keys=[assigned_to_user_id], lazy="select"
    )
    assigned_by: Mapped[Optional["User"]] = relationship(  # type: ignore[name-defined]
        "User", foreign_keys=[assigned_by_user_id], lazy="select"
    )


class ReviewerDecision(Base):
    """Formal reviewer decision on a patient match or individual criterion evaluation."""

    __tablename__ = "reviewer_decisions"

    reviewer_decision_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    patient_match_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("patient_matches.patient_match_id"), nullable=False)
    criterion_evaluation_id: Mapped[Optional[int]] = mapped_column(
        BigInteger, ForeignKey("criterion_evaluations.criterion_evaluation_id"), nullable=True
    )
    reviewer_user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.user_id"), nullable=False)
    decision: Mapped[str] = mapped_column(String(30), nullable=False)
    decision_reason: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)

    # relationships
    patient_match: Mapped["PatientMatch"] = relationship("PatientMatch", back_populates="reviewer_decisions", lazy="select")
    criterion_evaluation: Mapped[Optional["CriterionEvaluation"]] = relationship(
        "CriterionEvaluation", back_populates="reviewer_decisions", lazy="select"
    )


class PatientConsent(Base):
    """Consent record for a patient, optionally scoped to a specific trial."""

    __tablename__ = "patient_consents"

    patient_consent_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    patient_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("patients.patient_id"), nullable=False)
    trial_id: Mapped[Optional[int]] = mapped_column(BigInteger, ForeignKey("trials.trial_id"), nullable=True)
    consent_type: Mapped[str] = mapped_column(String(30), nullable=False)
    consent_status: Mapped[str] = mapped_column(String(20), nullable=False, default="unknown")
    effective_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)
    expires_at: Mapped[Optional[datetime]] = mapped_column(DATETIME, nullable=True)
    recorded_by_user_id: Mapped[Optional[int]] = mapped_column(BigInteger, ForeignKey("users.user_id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)
