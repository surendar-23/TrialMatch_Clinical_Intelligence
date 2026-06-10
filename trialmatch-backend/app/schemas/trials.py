"""Trial schemas: trials, trial_versions, trial_documents,
trial_document_sections, eligibility_criteria, criterion_rules."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


# ---------------------------------------------------------------------------
# Trial
# ---------------------------------------------------------------------------

TrialPhase = Literal[
    "early_phase_1",
    "phase_1",
    "phase_1_2",
    "phase_2",
    "phase_2_3",
    "phase_3",
    "phase_4",
    "not_applicable",
    "unknown",
]

TrialStatus = Literal[
    "draft",
    "recruiting",
    "active_not_recruiting",
    "completed",
    "terminated",
    "unknown",
]


class TrialCreate(BaseModel):
    owning_organization_id: int | None = None
    registry_source: str = Field(
        default="manual",
        max_length=80,
        description="Source registry identifier, e.g. clinicaltrials_gov",
    )
    registry_id: str = Field(
        max_length=120,
        description="Registry-assigned identifier such as NCT number",
    )
    trial_title: str = Field(max_length=500)
    phase: TrialPhase = Field(default="unknown")
    therapeutic_area: str | None = Field(default=None, max_length=180)
    trial_status: TrialStatus = Field(default="draft")


class TrialUpdate(BaseModel):
    owning_organization_id: int | None = None
    registry_source: str | None = Field(default=None, max_length=80)
    registry_id: str | None = Field(default=None, max_length=120)
    trial_title: str | None = Field(default=None, max_length=500)
    phase: TrialPhase | None = None
    therapeutic_area: str | None = Field(default=None, max_length=180)
    trial_status: TrialStatus | None = None


class TrialRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    trial_id: int
    owning_organization_id: int | None
    registry_source: str
    registry_id: str
    trial_title: str
    phase: str
    therapeutic_area: str | None
    trial_status: str
    created_at: datetime
    updated_at: datetime


# ---------------------------------------------------------------------------
# TrialVersion
# ---------------------------------------------------------------------------

TrialVersionStatus = Literal["draft", "reviewed", "approved", "retired"]


class TrialVersionCreate(BaseModel):
    trial_id: int
    version_label: str = Field(max_length=120, description="Human-readable version label, e.g. v1.0")
    protocol_number: str | None = Field(default=None, max_length=120)
    protocol_date: date | None = None
    version_status: TrialVersionStatus = Field(default="draft")
    source_hash: str | None = Field(
        default=None, max_length=64, description="SHA-256 of the source document"
    )
    created_by_user_id: int | None = None


class TrialVersionUpdate(BaseModel):
    version_label: str | None = Field(default=None, max_length=120)
    protocol_number: str | None = Field(default=None, max_length=120)
    protocol_date: date | None = None
    version_status: TrialVersionStatus | None = None
    source_hash: str | None = Field(default=None, max_length=64)


class TrialVersionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    trial_version_id: int
    trial_id: int
    version_label: str
    protocol_number: str | None
    protocol_date: date | None
    version_status: str
    source_hash: str | None
    created_by_user_id: int | None
    created_at: datetime


# ---------------------------------------------------------------------------
# TrialDocument
# ---------------------------------------------------------------------------

TrialDocumentType = Literal[
    "protocol", "registry_record", "amendment", "manual_entry", "other"
]


class TrialDocumentCreate(BaseModel):
    trial_version_id: int
    document_type: TrialDocumentType = Field(default="protocol")
    document_title: str = Field(max_length=300)
    document_text: str = Field(description="Full document text content")
    source_uri: str | None = Field(default=None, max_length=800)
    content_hash: str | None = Field(
        default=None, max_length=64, description="SHA-256 of document_text"
    )
    uploaded_by_user_id: int | None = None


class TrialDocumentUpdate(BaseModel):
    document_type: TrialDocumentType | None = None
    document_title: str | None = Field(default=None, max_length=300)
    document_text: str | None = None
    source_uri: str | None = Field(default=None, max_length=800)
    content_hash: str | None = Field(default=None, max_length=64)


class TrialDocumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    trial_document_id: int
    trial_version_id: int
    document_type: str
    document_title: str
    document_text: str
    source_uri: str | None
    content_hash: str | None
    uploaded_by_user_id: int | None
    created_at: datetime


# ---------------------------------------------------------------------------
# TrialDocumentSection
# ---------------------------------------------------------------------------

SectionType = Literal["inclusion", "exclusion", "background", "schedule", "other"]


class TrialDocumentSectionCreate(BaseModel):
    trial_document_id: int
    section_type: SectionType = Field(default="other")
    section_heading: str | None = Field(default=None, max_length=300)
    section_text: str
    section_order: int = Field(default=1, ge=1, description="Display ordering within the document")


class TrialDocumentSectionUpdate(BaseModel):
    section_type: SectionType | None = None
    section_heading: str | None = Field(default=None, max_length=300)
    section_text: str | None = None
    section_order: int | None = Field(default=None, ge=1)


class TrialDocumentSectionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    trial_document_section_id: int
    trial_document_id: int
    section_type: str
    section_heading: str | None
    section_text: str
    section_order: int
    created_at: datetime


# ---------------------------------------------------------------------------
# EligibilityCriterion
# ---------------------------------------------------------------------------

CriterionPolarity = Literal["inclusion", "exclusion"]

CriterionType = Literal[
    "demographic",
    "condition",
    "lab",
    "medication",
    "procedure",
    "allergy",
    "document_text",
    "consent",
    "other",
]

CriterionReviewStatus = Literal["draft", "needs_review", "approved", "rejected"]


class EligibilityCriterionCreate(BaseModel):
    trial_version_id: int
    trial_document_section_id: int | None = None
    criterion_order: int = Field(default=1, ge=1)
    polarity: CriterionPolarity
    criterion_type: CriterionType = Field(default="other")
    raw_text: str = Field(description="Original text from protocol document")
    normalized_text: str | None = Field(
        default=None, description="NLP-normalized version of the criterion"
    )
    review_status: CriterionReviewStatus = Field(default="draft")
    reviewed_by_user_id: int | None = None
    reviewed_at: datetime | None = None


class EligibilityCriterionUpdate(BaseModel):
    trial_document_section_id: int | None = None
    criterion_order: int | None = Field(default=None, ge=1)
    polarity: CriterionPolarity | None = None
    criterion_type: CriterionType | None = None
    raw_text: str | None = None
    normalized_text: str | None = None
    review_status: CriterionReviewStatus | None = None
    reviewed_by_user_id: int | None = None
    reviewed_at: datetime | None = None


class EligibilityCriterionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    eligibility_criterion_id: int
    trial_version_id: int
    trial_document_section_id: int | None
    criterion_order: int
    polarity: str
    criterion_type: str
    raw_text: str
    normalized_text: str | None
    review_status: str
    reviewed_by_user_id: int | None
    reviewed_at: datetime | None
    created_at: datetime
    updated_at: datetime


# ---------------------------------------------------------------------------
# CriterionRule
# ---------------------------------------------------------------------------

RuleType = Literal[
    "min_age",
    "max_age",
    "sex",
    "diagnosis_present",
    "diagnosis_absent",
    "lab_threshold",
    "medication_present",
    "medication_absent",
    "procedure_present",
    "procedure_absent",
    "allergy_present",
    "allergy_absent",
    "text_mention",
    "consent_required",
    "custom",
]

OperatorSymbol = Literal[
    "=", "!=", ">", ">=", "<", "<=", "between", "contains", "present", "absent", "unknown"
]


class CriterionRuleCreate(BaseModel):
    eligibility_criterion_id: int
    concept_id: int | None = Field(
        default=None, description="Linked terminology concept, if applicable"
    )
    rule_type: RuleType
    operator_symbol: OperatorSymbol = Field(default="unknown")
    value_number: Decimal | None = Field(
        default=None, description="Primary numeric threshold value"
    )
    value_number_high: Decimal | None = Field(
        default=None, description="Upper bound for between-operator rules"
    )
    value_text: str | None = Field(default=None, max_length=500)
    unit: str | None = Field(default=None, max_length=80)
    lookback_days: int | None = Field(
        default=None, ge=0, description="Observation lookback window in days"
    )
    logic_group: str | None = Field(
        default=None,
        max_length=80,
        description="Label grouping related rules for AND/OR logic",
    )
    structured_rule: dict | None = Field(
        default=None, description="Machine-executable rule as JSON object"
    )
    confidence_score: Decimal = Field(default=Decimal("1.0000"), ge=0, le=1)


class CriterionRuleUpdate(BaseModel):
    concept_id: int | None = None
    rule_type: RuleType | None = None
    operator_symbol: OperatorSymbol | None = None
    value_number: Decimal | None = None
    value_number_high: Decimal | None = None
    value_text: str | None = Field(default=None, max_length=500)
    unit: str | None = Field(default=None, max_length=80)
    lookback_days: int | None = Field(default=None, ge=0)
    logic_group: str | None = Field(default=None, max_length=80)
    structured_rule: dict | None = None
    confidence_score: Decimal | None = Field(default=None, ge=0, le=1)


class CriterionRuleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    criterion_rule_id: int
    eligibility_criterion_id: int
    concept_id: int | None
    rule_type: str
    operator_symbol: str
    value_number: Decimal | None
    value_number_high: Decimal | None
    value_text: str | None
    unit: str | None
    lookback_days: int | None
    logic_group: str | None
    structured_rule: dict | None
    confidence_score: Decimal
    created_at: datetime
    updated_at: datetime
