"""Matching schemas: screening_cohorts, cohort_patients, match_runs,
patient_matches, criterion_evaluations, screening_flags,
reviewer_decisions, missing_data_items."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


# ---------------------------------------------------------------------------
# ScreeningCohort
# ---------------------------------------------------------------------------

CohortStatus = Literal["draft", "ready", "screened", "archived"]


class ScreeningCohortCreate(BaseModel):
    trial_version_id: int
    site_id: int | None = None
    cohort_name: str = Field(max_length=180)
    cohort_status: CohortStatus = Field(default="draft")
    created_by_user_id: int | None = None


class ScreeningCohortUpdate(BaseModel):
    cohort_name: str | None = Field(default=None, max_length=180)
    cohort_status: CohortStatus | None = None


class ScreeningCohortRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    screening_cohort_id: int
    trial_version_id: int
    site_id: int | None
    cohort_name: str
    cohort_status: str
    created_by_user_id: int | None
    created_at: datetime
    updated_at: datetime


# ---------------------------------------------------------------------------
# CohortPatient
# ---------------------------------------------------------------------------


class CohortPatientCreate(BaseModel):
    screening_cohort_id: int
    patient_id: int
    added_by_user_id: int | None = None


class CohortPatientUpdate(BaseModel):
    """No updatable fields; use create/delete only."""


class CohortPatientRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    cohort_patient_id: int
    screening_cohort_id: int
    patient_id: int
    added_by_user_id: int | None
    added_at: datetime


# ---------------------------------------------------------------------------
# MatchRun
# ---------------------------------------------------------------------------

RunStatus = Literal["queued", "running", "completed", "failed", "cancelled"]


class MatchRunCreate(BaseModel):
    screening_cohort_id: int
    trial_version_id: int
    model_version_id: int | None = Field(
        default=None,
        description="NLP model version used for explanation generation, if any",
    )
    started_by_user_id: int | None = None
    matching_algorithm_version: str = Field(
        default="rules-v1",
        max_length=120,
        description="Version tag of the matching algorithm implementation",
    )
    configuration: dict | None = Field(
        default=None, description="Runtime configuration JSON for this match run"
    )


class MatchRunUpdate(BaseModel):
    run_status: RunStatus | None = None
    completed_at: datetime | None = None
    error_message: str | None = None


class MatchRunRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    match_run_id: int
    screening_cohort_id: int
    trial_version_id: int
    model_version_id: int | None
    started_by_user_id: int | None
    run_status: str
    started_at: datetime
    completed_at: datetime | None
    matching_algorithm_version: str
    configuration: dict | None
    error_message: str | None


# ---------------------------------------------------------------------------
# PatientMatch
# ---------------------------------------------------------------------------

MatchOverallStatus = Literal["eligible", "partial", "needs_review", "excluded"]


class PatientMatchCreate(BaseModel):
    match_run_id: int
    patient_id: int
    overall_status: MatchOverallStatus = Field(default="needs_review")
    match_score: Decimal = Field(
        default=Decimal("0.00"),
        ge=0,
        le=100,
        description="0-100 composite eligibility score",
    )
    inclusion_pass_count: int = Field(default=0, ge=0)
    inclusion_total_count: int = Field(default=0, ge=0)
    exclusion_hit_count: int = Field(
        default=0, ge=0, description="Number of exclusion criteria that fired"
    )
    missing_data_count: int = Field(default=0, ge=0)
    plain_language_summary: str | None = Field(
        default=None,
        description="Human-readable explanation of the match result",
    )


class PatientMatchUpdate(BaseModel):
    overall_status: MatchOverallStatus | None = None
    match_score: Decimal | None = Field(default=None, ge=0, le=100)
    inclusion_pass_count: int | None = Field(default=None, ge=0)
    inclusion_total_count: int | None = Field(default=None, ge=0)
    exclusion_hit_count: int | None = Field(default=None, ge=0)
    missing_data_count: int | None = Field(default=None, ge=0)
    plain_language_summary: str | None = None


class PatientMatchRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    patient_match_id: int
    match_run_id: int
    patient_id: int
    overall_status: str
    match_score: Decimal
    inclusion_pass_count: int
    inclusion_total_count: int
    exclusion_hit_count: int
    missing_data_count: int
    plain_language_summary: str | None
    created_at: datetime
    updated_at: datetime


# ---------------------------------------------------------------------------
# CriterionEvaluation
# ---------------------------------------------------------------------------

EvaluationResult = Literal["passed", "failed", "unknown", "not_applicable"]


class CriterionEvaluationCreate(BaseModel):
    patient_match_id: int
    criterion_rule_id: int
    evaluation_result: EvaluationResult = Field(default="unknown")
    confidence_score: Decimal = Field(default=Decimal("1.0000"), ge=0, le=1)
    evidence_summary: str | None = Field(
        default=None,
        description="Plain-language summary of evidence used to reach this result",
    )
    computed_value_number: Decimal | None = Field(
        default=None,
        description="Numeric value extracted from patient data for comparison",
    )
    computed_value_text: str | None = Field(default=None, max_length=500)
    computed_unit: str | None = Field(default=None, max_length=80)
    evaluated_at: datetime | None = None


class CriterionEvaluationUpdate(BaseModel):
    evaluation_result: EvaluationResult | None = None
    confidence_score: Decimal | None = Field(default=None, ge=0, le=1)
    evidence_summary: str | None = None
    computed_value_number: Decimal | None = None
    computed_value_text: str | None = Field(default=None, max_length=500)
    computed_unit: str | None = Field(default=None, max_length=80)


class CriterionEvaluationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    criterion_evaluation_id: int
    patient_match_id: int
    criterion_rule_id: int
    evaluation_result: str
    confidence_score: Decimal
    evidence_summary: str | None
    computed_value_number: Decimal | None
    computed_value_text: str | None
    computed_unit: str | None
    evaluated_at: datetime


# ---------------------------------------------------------------------------
# ScreeningFlag
# ---------------------------------------------------------------------------

FlagCategory = Literal[
    "exclusion_conflict",
    "missing_data",
    "data_quality",
    "model_confidence",
    "manual_review",
    "other",
]
FlagSeverity = Literal["info", "warning", "critical"]
FlagStatus = Literal["open", "acknowledged", "resolved"]


class ScreeningFlagCreate(BaseModel):
    patient_match_id: int
    criterion_evaluation_id: int | None = None
    flag_category: FlagCategory = Field(default="other")
    severity: FlagSeverity = Field(default="warning")
    flag_text: str = Field(max_length=800)
    status: FlagStatus = Field(default="open")


class ScreeningFlagUpdate(BaseModel):
    flag_category: FlagCategory | None = None
    severity: FlagSeverity | None = None
    flag_text: str | None = Field(default=None, max_length=800)
    status: FlagStatus | None = None
    resolved_by_user_id: int | None = None
    resolved_at: datetime | None = None


class ScreeningFlagRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    screening_flag_id: int
    patient_match_id: int
    criterion_evaluation_id: int | None
    flag_category: str
    severity: str
    flag_text: str
    status: str
    created_at: datetime
    resolved_by_user_id: int | None
    resolved_at: datetime | None


# ---------------------------------------------------------------------------
# ReviewerDecision
# ---------------------------------------------------------------------------

ReviewDecision = Literal[
    "eligible",
    "ineligible",
    "needs_more_info",
    "override_include",
    "override_exclude",
]


class ReviewerDecisionCreate(BaseModel):
    patient_match_id: int
    criterion_evaluation_id: int | None = Field(
        default=None,
        description="If set, this decision pertains to a specific criterion evaluation",
    )
    reviewer_user_id: int
    decision: ReviewDecision
    decision_reason: str = Field(
        description="Mandatory free-text rationale for the decision"
    )


class ReviewerDecisionUpdate(BaseModel):
    """Reviewer decisions are append-only in practice; use a new record to supersede."""


class ReviewerDecisionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    reviewer_decision_id: int
    patient_match_id: int
    criterion_evaluation_id: int | None
    reviewer_user_id: int
    decision: str
    decision_reason: str
    created_at: datetime


# ---------------------------------------------------------------------------
# MissingDataItem
# ---------------------------------------------------------------------------

MissingDataType = Literal[
    "lab", "diagnosis", "medication", "procedure", "document", "consent", "demographic", "other"
]
MissingDataStatus = Literal["open", "requested", "resolved", "waived"]


class MissingDataItemCreate(BaseModel):
    patient_match_id: int
    criterion_rule_id: int
    missing_data_type: MissingDataType = Field(default="other")
    description: str = Field(max_length=700, description="What data is needed and why")
    status: MissingDataStatus = Field(default="open")


class MissingDataItemUpdate(BaseModel):
    missing_data_type: MissingDataType | None = None
    description: str | None = Field(default=None, max_length=700)
    status: MissingDataStatus | None = None
    resolved_by_user_id: int | None = None
    resolved_at: datetime | None = None


class MissingDataItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    missing_data_item_id: int
    patient_match_id: int
    criterion_rule_id: int
    missing_data_type: str
    description: str
    status: str
    resolved_by_user_id: int | None
    resolved_at: datetime | None
    created_at: datetime
