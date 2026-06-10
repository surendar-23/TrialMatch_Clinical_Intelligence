"""Patient clinical data ORM models: patients, patient_identifiers, encounters, conditions,
observations, medications, procedures, allergies, clinical_documents, document_mentions."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import BigInteger, ForeignKey, String, Text, DATETIME, Date, Numeric, Boolean
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Patient(Base):
    """De-identified patient record owned by an organization."""

    __tablename__ = "patients"

    patient_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    organization_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("organizations.organization_id"), nullable=False)
    site_id: Mapped[Optional[int]] = mapped_column(BigInteger, ForeignKey("sites.site_id"), nullable=True)
    patient_public_id: Mapped[str] = mapped_column(String(80), nullable=False)
    first_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    last_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    date_of_birth: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    sex_at_birth: Mapped[str] = mapped_column(String(20), nullable=False, default="unknown")
    gender_identity: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    race: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    ethnicity: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    deceased_at: Mapped[Optional[datetime]] = mapped_column(DATETIME, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)

    # relationships
    identifiers: Mapped[list["PatientIdentifier"]] = relationship("PatientIdentifier", back_populates="patient", lazy="select")
    encounters: Mapped[list["Encounter"]] = relationship("Encounter", back_populates="patient", lazy="select")
    conditions: Mapped[list["Condition"]] = relationship("Condition", back_populates="patient", lazy="select")
    observations: Mapped[list["Observation"]] = relationship("Observation", back_populates="patient", lazy="select")
    medications: Mapped[list["Medication"]] = relationship("Medication", back_populates="patient", lazy="select")
    procedures: Mapped[list["Procedure"]] = relationship("Procedure", back_populates="patient", lazy="select")
    allergies: Mapped[list["Allergy"]] = relationship("Allergy", back_populates="patient", lazy="select")
    clinical_documents: Mapped[list["ClinicalDocument"]] = relationship("ClinicalDocument", back_populates="patient", lazy="select")


class PatientIdentifier(Base):
    """External identifier for a patient within a data source (MRN, FHIR ID, etc.)."""

    __tablename__ = "patient_identifiers"

    patient_identifier_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    patient_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("patients.patient_id"), nullable=False)
    data_source_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("data_sources.data_source_id"), nullable=False)
    identifier_type: Mapped[str] = mapped_column(String(80), nullable=False)
    identifier_value: Mapped[str] = mapped_column(String(160), nullable=False)
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)

    # relationships
    patient: Mapped["Patient"] = relationship("Patient", back_populates="identifiers", lazy="select")


class Encounter(Base):
    """Clinical encounter (office visit, admission, procedure, telehealth, etc.)."""

    __tablename__ = "encounters"

    encounter_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    patient_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("patients.patient_id"), nullable=False)
    site_id: Mapped[Optional[int]] = mapped_column(BigInteger, ForeignKey("sites.site_id"), nullable=True)
    data_source_id: Mapped[Optional[int]] = mapped_column(BigInteger, ForeignKey("data_sources.data_source_id"), nullable=True)
    encounter_type: Mapped[str] = mapped_column(String(30), nullable=False, default="other")
    encounter_start: Mapped[datetime] = mapped_column(DATETIME, nullable=False)
    encounter_end: Mapped[Optional[datetime]] = mapped_column(DATETIME, nullable=True)
    external_encounter_id: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)

    # relationships
    patient: Mapped["Patient"] = relationship("Patient", back_populates="encounters", lazy="select")
    conditions: Mapped[list["Condition"]] = relationship("Condition", back_populates="encounter", lazy="select")
    observations: Mapped[list["Observation"]] = relationship("Observation", back_populates="encounter", lazy="select")
    medications: Mapped[list["Medication"]] = relationship("Medication", back_populates="encounter", lazy="select")
    procedures: Mapped[list["Procedure"]] = relationship("Procedure", back_populates="encounter", lazy="select")
    clinical_documents: Mapped[list["ClinicalDocument"]] = relationship("ClinicalDocument", back_populates="encounter", lazy="select")


class Condition(Base):
    """Diagnosed condition or problem recorded for a patient."""

    __tablename__ = "conditions"

    condition_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    patient_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("patients.patient_id"), nullable=False)
    encounter_id: Mapped[Optional[int]] = mapped_column(BigInteger, ForeignKey("encounters.encounter_id"), nullable=True)
    concept_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("concepts.concept_id"), nullable=False)
    diagnosis_code_raw: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    diagnosis_text_raw: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    clinical_status: Mapped[str] = mapped_column(String(20), nullable=False, default="unknown")
    verification_status: Mapped[str] = mapped_column(String(30), nullable=False, default="unknown")
    onset_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    resolution_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    data_source_id: Mapped[Optional[int]] = mapped_column(BigInteger, ForeignKey("data_sources.data_source_id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)

    # relationships
    patient: Mapped["Patient"] = relationship("Patient", back_populates="conditions", lazy="select")
    encounter: Mapped[Optional["Encounter"]] = relationship("Encounter", back_populates="conditions", lazy="select")


class Observation(Base):
    """Lab result, vital sign, measurement, or clinical score for a patient."""

    __tablename__ = "observations"

    observation_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    patient_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("patients.patient_id"), nullable=False)
    encounter_id: Mapped[Optional[int]] = mapped_column(BigInteger, ForeignKey("encounters.encounter_id"), nullable=True)
    concept_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("concepts.concept_id"), nullable=False)
    observation_type: Mapped[str] = mapped_column(String(20), nullable=False, default="lab")
    value_number: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 6), nullable=True)
    value_text: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    unit: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    reference_range_low: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 6), nullable=True)
    reference_range_high: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 6), nullable=True)
    abnormal_flag: Mapped[str] = mapped_column(String(20), nullable=False, default="unknown")
    effective_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)
    data_source_id: Mapped[Optional[int]] = mapped_column(BigInteger, ForeignKey("data_sources.data_source_id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)

    # relationships
    patient: Mapped["Patient"] = relationship("Patient", back_populates="observations", lazy="select")
    encounter: Mapped[Optional["Encounter"]] = relationship("Encounter", back_populates="observations", lazy="select")


class Medication(Base):
    """Medication order or administration record for a patient."""

    __tablename__ = "medications"

    medication_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    patient_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("patients.patient_id"), nullable=False)
    encounter_id: Mapped[Optional[int]] = mapped_column(BigInteger, ForeignKey("encounters.encounter_id"), nullable=True)
    concept_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("concepts.concept_id"), nullable=False)
    medication_text_raw: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="unknown")
    route: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    dose: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    frequency: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    start_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    end_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    data_source_id: Mapped[Optional[int]] = mapped_column(BigInteger, ForeignKey("data_sources.data_source_id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)

    # relationships
    patient: Mapped["Patient"] = relationship("Patient", back_populates="medications", lazy="select")
    encounter: Mapped[Optional["Encounter"]] = relationship("Encounter", back_populates="medications", lazy="select")


class Procedure(Base):
    """Clinical procedure performed on or scheduled for a patient."""

    __tablename__ = "procedures"

    procedure_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    patient_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("patients.patient_id"), nullable=False)
    encounter_id: Mapped[Optional[int]] = mapped_column(BigInteger, ForeignKey("encounters.encounter_id"), nullable=True)
    concept_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("concepts.concept_id"), nullable=False)
    procedure_text_raw: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    performed_at: Mapped[Optional[datetime]] = mapped_column(DATETIME, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="performed")
    data_source_id: Mapped[Optional[int]] = mapped_column(BigInteger, ForeignKey("data_sources.data_source_id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)

    # relationships
    patient: Mapped["Patient"] = relationship("Patient", back_populates="procedures", lazy="select")
    encounter: Mapped[Optional["Encounter"]] = relationship("Encounter", back_populates="procedures", lazy="select")


class Allergy(Base):
    """Allergy or intolerance record for a patient."""

    __tablename__ = "allergies"

    allergy_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    patient_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("patients.patient_id"), nullable=False)
    concept_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("concepts.concept_id"), nullable=False)
    allergy_text_raw: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    reaction: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    severity: Mapped[str] = mapped_column(String(20), nullable=False, default="unknown")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")
    recorded_at: Mapped[Optional[datetime]] = mapped_column(DATETIME, nullable=True)
    data_source_id: Mapped[Optional[int]] = mapped_column(BigInteger, ForeignKey("data_sources.data_source_id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)

    # relationships
    patient: Mapped["Patient"] = relationship("Patient", back_populates="allergies", lazy="select")


class ClinicalDocument(Base):
    """Free-text clinical document (progress note, discharge summary, pathology report, etc.)."""

    __tablename__ = "clinical_documents"

    clinical_document_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    patient_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("patients.patient_id"), nullable=False)
    encounter_id: Mapped[Optional[int]] = mapped_column(BigInteger, ForeignKey("encounters.encounter_id"), nullable=True)
    data_source_id: Mapped[Optional[int]] = mapped_column(BigInteger, ForeignKey("data_sources.data_source_id"), nullable=True)
    document_type: Mapped[str] = mapped_column(String(30), nullable=False, default="other")
    document_title: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    document_text: Mapped[str] = mapped_column(Text, nullable=False)
    authored_at: Mapped[Optional[datetime]] = mapped_column(DATETIME, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)

    # relationships
    patient: Mapped["Patient"] = relationship("Patient", back_populates="clinical_documents", lazy="select")
    encounter: Mapped[Optional["Encounter"]] = relationship("Encounter", back_populates="clinical_documents", lazy="select")
    mentions: Mapped[list["DocumentMention"]] = relationship("DocumentMention", back_populates="clinical_document", lazy="select")


class DocumentMention(Base):
    """NLP-extracted concept mention within a clinical document."""

    __tablename__ = "document_mentions"

    document_mention_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    clinical_document_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("clinical_documents.clinical_document_id"), nullable=False
    )
    concept_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("concepts.concept_id"), nullable=False)
    mention_text: Mapped[str] = mapped_column(String(500), nullable=False)
    section_name: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    negated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    temporality: Mapped[str] = mapped_column(String(20), nullable=False, default="unknown")
    confidence_score: Mapped[Decimal] = mapped_column(Numeric(5, 4), nullable=False, default=Decimal("1.0000"))
    created_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)

    # relationships
    clinical_document: Mapped["ClinicalDocument"] = relationship("ClinicalDocument", back_populates="mentions", lazy="select")
