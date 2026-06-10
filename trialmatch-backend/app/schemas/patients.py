"""Patient schemas: patients, encounters, conditions, observations,
medications, procedures, allergies, clinical_documents."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


# ---------------------------------------------------------------------------
# Patient
# ---------------------------------------------------------------------------

SexAtBirth = Literal["female", "male", "intersex", "unknown"]


class PatientCreate(BaseModel):
    organization_id: int
    site_id: int | None = None
    patient_public_id: str = Field(
        max_length=80,
        description="De-identified public identifier for the patient, e.g. PT-1001",
    )
    first_name: str | None = Field(default=None, max_length=120)
    last_name: str | None = Field(default=None, max_length=120)
    date_of_birth: date | None = None
    sex_at_birth: SexAtBirth = Field(default="unknown")
    gender_identity: str | None = Field(default=None, max_length=80)
    race: str | None = Field(default=None, max_length=120)
    ethnicity: str | None = Field(default=None, max_length=120)
    deceased_at: datetime | None = None


class PatientUpdate(BaseModel):
    site_id: int | None = None
    first_name: str | None = Field(default=None, max_length=120)
    last_name: str | None = Field(default=None, max_length=120)
    date_of_birth: date | None = None
    sex_at_birth: SexAtBirth | None = None
    gender_identity: str | None = Field(default=None, max_length=80)
    race: str | None = Field(default=None, max_length=120)
    ethnicity: str | None = Field(default=None, max_length=120)
    deceased_at: datetime | None = None


class PatientRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    patient_id: int
    organization_id: int
    site_id: int | None
    patient_public_id: str
    first_name: str | None
    last_name: str | None
    date_of_birth: date | None
    sex_at_birth: str
    gender_identity: str | None
    race: str | None
    ethnicity: str | None
    deceased_at: datetime | None
    created_at: datetime
    updated_at: datetime


# ---------------------------------------------------------------------------
# Encounter
# ---------------------------------------------------------------------------

EncounterType = Literal[
    "office_visit", "admission", "emergency", "procedure", "telehealth", "lab_only", "other"
]


class EncounterCreate(BaseModel):
    patient_id: int
    site_id: int | None = None
    data_source_id: int | None = None
    encounter_type: EncounterType = Field(default="other")
    encounter_start: datetime
    encounter_end: datetime | None = None
    external_encounter_id: str | None = Field(
        default=None,
        max_length=160,
        description="Source-system encounter identifier",
    )


class EncounterUpdate(BaseModel):
    site_id: int | None = None
    encounter_type: EncounterType | None = None
    encounter_start: datetime | None = None
    encounter_end: datetime | None = None
    external_encounter_id: str | None = Field(default=None, max_length=160)


class EncounterRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    encounter_id: int
    patient_id: int
    site_id: int | None
    data_source_id: int | None
    encounter_type: str
    encounter_start: datetime
    encounter_end: datetime | None
    external_encounter_id: str | None
    created_at: datetime


# ---------------------------------------------------------------------------
# Condition
# ---------------------------------------------------------------------------

ClinicalStatus = Literal["active", "resolved", "historical", "unknown"]
VerificationStatus = Literal[
    "confirmed", "unconfirmed", "refuted", "entered_in_error", "unknown"
]


class ConditionCreate(BaseModel):
    patient_id: int
    encounter_id: int | None = None
    concept_id: int = Field(description="Normalized terminology concept for this diagnosis")
    diagnosis_code_raw: str | None = Field(
        default=None, max_length=120, description="Raw code from source system, e.g. ICD-10"
    )
    diagnosis_text_raw: str | None = Field(
        default=None, max_length=500, description="Free-text diagnosis as recorded in source"
    )
    clinical_status: ClinicalStatus = Field(default="unknown")
    verification_status: VerificationStatus = Field(default="unknown")
    onset_date: date | None = None
    resolution_date: date | None = None
    data_source_id: int | None = None


class ConditionUpdate(BaseModel):
    encounter_id: int | None = None
    diagnosis_code_raw: str | None = Field(default=None, max_length=120)
    diagnosis_text_raw: str | None = Field(default=None, max_length=500)
    clinical_status: ClinicalStatus | None = None
    verification_status: VerificationStatus | None = None
    onset_date: date | None = None
    resolution_date: date | None = None


class ConditionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    condition_id: int
    patient_id: int
    encounter_id: int | None
    concept_id: int
    diagnosis_code_raw: str | None
    diagnosis_text_raw: str | None
    clinical_status: str
    verification_status: str
    onset_date: date | None
    resolution_date: date | None
    data_source_id: int | None
    created_at: datetime


# ---------------------------------------------------------------------------
# Observation
# ---------------------------------------------------------------------------

ObservationType = Literal["lab", "vital", "measurement", "score", "other"]
AbnormalFlag = Literal["normal", "low", "high", "critical_low", "critical_high", "unknown"]


class ObservationCreate(BaseModel):
    patient_id: int
    encounter_id: int | None = None
    concept_id: int = Field(description="LOINC or local concept for this observation")
    observation_type: ObservationType = Field(default="lab")
    value_number: Decimal | None = None
    value_text: str | None = Field(default=None, max_length=500)
    unit: str | None = Field(default=None, max_length=80)
    reference_range_low: Decimal | None = None
    reference_range_high: Decimal | None = None
    abnormal_flag: AbnormalFlag = Field(default="unknown")
    effective_at: datetime = Field(description="Clinically relevant datetime of the observation")
    data_source_id: int | None = None


class ObservationUpdate(BaseModel):
    encounter_id: int | None = None
    observation_type: ObservationType | None = None
    value_number: Decimal | None = None
    value_text: str | None = Field(default=None, max_length=500)
    unit: str | None = Field(default=None, max_length=80)
    reference_range_low: Decimal | None = None
    reference_range_high: Decimal | None = None
    abnormal_flag: AbnormalFlag | None = None
    effective_at: datetime | None = None


class ObservationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    observation_id: int
    patient_id: int
    encounter_id: int | None
    concept_id: int
    observation_type: str
    value_number: Decimal | None
    value_text: str | None
    unit: str | None
    reference_range_low: Decimal | None
    reference_range_high: Decimal | None
    abnormal_flag: str
    effective_at: datetime
    data_source_id: int | None
    created_at: datetime


# ---------------------------------------------------------------------------
# Medication
# ---------------------------------------------------------------------------

MedicationStatus = Literal["active", "completed", "stopped", "on_hold", "unknown"]


class MedicationCreate(BaseModel):
    patient_id: int
    encounter_id: int | None = None
    concept_id: int = Field(description="RxNorm or local concept for this medication")
    medication_text_raw: str | None = Field(
        default=None, max_length=500, description="Free-text medication as recorded"
    )
    status: MedicationStatus = Field(default="unknown")
    route: str | None = Field(default=None, max_length=80)
    dose: str | None = Field(default=None, max_length=120)
    frequency: str | None = Field(default=None, max_length=120)
    start_date: date | None = None
    end_date: date | None = None
    data_source_id: int | None = None


class MedicationUpdate(BaseModel):
    encounter_id: int | None = None
    medication_text_raw: str | None = Field(default=None, max_length=500)
    status: MedicationStatus | None = None
    route: str | None = Field(default=None, max_length=80)
    dose: str | None = Field(default=None, max_length=120)
    frequency: str | None = Field(default=None, max_length=120)
    start_date: date | None = None
    end_date: date | None = None


class MedicationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    medication_id: int
    patient_id: int
    encounter_id: int | None
    concept_id: int
    medication_text_raw: str | None
    status: str
    route: str | None
    dose: str | None
    frequency: str | None
    start_date: date | None
    end_date: date | None
    data_source_id: int | None
    created_at: datetime


# ---------------------------------------------------------------------------
# Procedure
# ---------------------------------------------------------------------------

ProcedureStatus = Literal["performed", "scheduled", "cancelled", "unknown"]


class ProcedureCreate(BaseModel):
    patient_id: int
    encounter_id: int | None = None
    concept_id: int = Field(description="SNOMED or local concept for this procedure")
    procedure_text_raw: str | None = Field(
        default=None, max_length=500, description="Free-text procedure as recorded"
    )
    performed_at: datetime | None = None
    status: ProcedureStatus = Field(default="performed")
    data_source_id: int | None = None


class ProcedureUpdate(BaseModel):
    encounter_id: int | None = None
    procedure_text_raw: str | None = Field(default=None, max_length=500)
    performed_at: datetime | None = None
    status: ProcedureStatus | None = None


class ProcedureRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    procedure_id: int
    patient_id: int
    encounter_id: int | None
    concept_id: int
    procedure_text_raw: str | None
    performed_at: datetime | None
    status: str
    data_source_id: int | None
    created_at: datetime


# ---------------------------------------------------------------------------
# Allergy
# ---------------------------------------------------------------------------

AllergySeverity = Literal["mild", "moderate", "severe", "life_threatening", "unknown"]
AllergyStatus = Literal["active", "inactive", "unknown"]


class AllergyCreate(BaseModel):
    patient_id: int
    concept_id: int = Field(description="Terminology concept for the allergen")
    allergy_text_raw: str | None = Field(default=None, max_length=500)
    reaction: str | None = Field(default=None, max_length=500)
    severity: AllergySeverity = Field(default="unknown")
    status: AllergyStatus = Field(default="active")
    recorded_at: datetime | None = None
    data_source_id: int | None = None


class AllergyUpdate(BaseModel):
    allergy_text_raw: str | None = Field(default=None, max_length=500)
    reaction: str | None = Field(default=None, max_length=500)
    severity: AllergySeverity | None = None
    status: AllergyStatus | None = None
    recorded_at: datetime | None = None


class AllergyRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    allergy_id: int
    patient_id: int
    concept_id: int
    allergy_text_raw: str | None
    reaction: str | None
    severity: str
    status: str
    recorded_at: datetime | None
    data_source_id: int | None
    created_at: datetime


# ---------------------------------------------------------------------------
# ClinicalDocument
# ---------------------------------------------------------------------------

ClinicalDocumentType = Literal[
    "progress_note",
    "discharge_summary",
    "pathology",
    "radiology",
    "lab_report",
    "other",
]


class ClinicalDocumentCreate(BaseModel):
    patient_id: int
    encounter_id: int | None = None
    data_source_id: int | None = None
    document_type: ClinicalDocumentType = Field(default="other")
    document_title: str | None = Field(default=None, max_length=300)
    document_text: str = Field(description="Full document text; may be very large")
    authored_at: datetime | None = None


class ClinicalDocumentUpdate(BaseModel):
    encounter_id: int | None = None
    document_type: ClinicalDocumentType | None = None
    document_title: str | None = Field(default=None, max_length=300)
    document_text: str | None = None
    authored_at: datetime | None = None


class ClinicalDocumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    clinical_document_id: int
    patient_id: int
    encounter_id: int | None
    data_source_id: int | None
    document_type: str
    document_title: str | None
    document_text: str
    authored_at: datetime | None
    created_at: datetime
