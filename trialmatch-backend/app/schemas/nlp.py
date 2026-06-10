"""NLP schemas: model_versions, parser_runs, parser_outputs."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


# ---------------------------------------------------------------------------
# ModelVersion
# ---------------------------------------------------------------------------

TaskType = Literal[
    "criteria_parser",
    "patient_matcher",
    "explanation_generator",
    "note_extractor",
    "other",
]


class ModelVersionCreate(BaseModel):
    provider: str = Field(
        max_length=80, description="Model provider, e.g. anthropic, openai, local"
    )
    model_name: str = Field(max_length=160, description="Model family name, e.g. claude")
    model_version_label: str = Field(
        max_length=160,
        description="Specific version label, e.g. claude-3-5-sonnet-20241022",
    )
    task_type: TaskType
    prompt_version: str | None = Field(
        default=None,
        max_length=120,
        description="Identifier of the prompt template version used with this model",
    )
    configuration: dict | None = Field(
        default=None,
        description="Model-level configuration such as temperature and max_tokens",
    )
    is_active: bool = Field(default=True)


class ModelVersionUpdate(BaseModel):
    prompt_version: str | None = Field(default=None, max_length=120)
    configuration: dict | None = None
    is_active: bool | None = None


class ModelVersionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    model_version_id: int
    provider: str
    model_name: str
    model_version_label: str
    task_type: str
    prompt_version: str | None
    configuration: dict | None
    is_active: bool
    created_at: datetime


# ---------------------------------------------------------------------------
# ParserRun
# ---------------------------------------------------------------------------

ParserRunStatus = Literal["queued", "running", "completed", "failed", "cancelled"]


class ParserRunCreate(BaseModel):
    trial_version_id: int
    trial_document_id: int | None = Field(
        default=None,
        description="Specific document being parsed; None means the full trial version",
    )
    model_version_id: int
    started_by_user_id: int | None = None
    run_status: ParserRunStatus = Field(default="queued")
    started_at: datetime | None = None
    input_hash: str | None = Field(
        default=None,
        max_length=64,
        description="SHA-256 of the input text to detect redundant re-runs",
    )


class ParserRunUpdate(BaseModel):
    run_status: ParserRunStatus | None = None
    completed_at: datetime | None = None
    error_message: str | None = None


class ParserRunRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    parser_run_id: int
    trial_version_id: int
    trial_document_id: int | None
    model_version_id: int
    started_by_user_id: int | None
    run_status: str
    started_at: datetime
    completed_at: datetime | None
    input_hash: str | None
    error_message: str | None
    created_at: datetime


# ---------------------------------------------------------------------------
# ParserOutput
# ---------------------------------------------------------------------------


class ParserOutputCreate(BaseModel):
    parser_run_id: int
    eligibility_criterion_id: int | None = Field(
        default=None,
        description="Criterion record this output was used to create or update",
    )
    criterion_rule_id: int | None = Field(
        default=None,
        description="Rule record this output was used to create or update",
    )
    raw_output: dict = Field(
        description="Verbatim JSON response from the NLP model"
    )
    normalized_output: dict | None = Field(
        default=None,
        description="Post-processed, normalized version of raw_output",
    )
    confidence_score: Decimal = Field(default=Decimal("1.0000"), ge=0, le=1)


class ParserOutputUpdate(BaseModel):
    normalized_output: dict | None = None
    confidence_score: Decimal | None = Field(default=None, ge=0, le=1)


class ParserOutputRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    parser_output_id: int
    parser_run_id: int
    eligibility_criterion_id: int | None
    criterion_rule_id: int | None
    raw_output: dict
    normalized_output: dict | None
    confidence_score: Decimal
    created_at: datetime
