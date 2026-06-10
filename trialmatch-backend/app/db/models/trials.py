"""Trial and eligibility criteria ORM models: trials, trial_versions, trial_sites,
trial_documents, trial_document_sections, eligibility_criteria, criterion_rules, criterion_concepts."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import BigInteger, ForeignKey, String, Text, DATETIME, Date, Numeric, Integer, JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Trial(Base):
    """Clinical trial sourced from a registry or manual entry."""

    __tablename__ = "trials"

    trial_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    owning_organization_id: Mapped[Optional[int]] = mapped_column(
        BigInteger, ForeignKey("organizations.organization_id"), nullable=True
    )
    registry_source: Mapped[str] = mapped_column(String(80), nullable=False, default="manual")
    registry_id: Mapped[str] = mapped_column(String(120), nullable=False)
    trial_title: Mapped[str] = mapped_column(String(500), nullable=False)
    phase: Mapped[str] = mapped_column(String(30), nullable=False, default="unknown")
    therapeutic_area: Mapped[Optional[str]] = mapped_column(String(180), nullable=True)
    trial_status: Mapped[str] = mapped_column(String(30), nullable=False, default="draft")
    created_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)

    # relationships
    versions: Mapped[list["TrialVersion"]] = relationship("TrialVersion", back_populates="trial", lazy="select")
    trial_sites: Mapped[list["TrialSite"]] = relationship("TrialSite", back_populates="trial", lazy="select")


class TrialVersion(Base):
    """Versioned snapshot of a trial protocol (supports amendment tracking)."""

    __tablename__ = "trial_versions"

    trial_version_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    trial_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("trials.trial_id"), nullable=False)
    version_label: Mapped[str] = mapped_column(String(120), nullable=False)
    protocol_number: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    protocol_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    version_status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    source_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    created_by_user_id: Mapped[Optional[int]] = mapped_column(BigInteger, ForeignKey("users.user_id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)

    # relationships
    trial: Mapped["Trial"] = relationship("Trial", back_populates="versions", lazy="select")
    documents: Mapped[list["TrialDocument"]] = relationship("TrialDocument", back_populates="trial_version", lazy="select")
    eligibility_criteria: Mapped[list["EligibilityCriterion"]] = relationship(
        "EligibilityCriterion", back_populates="trial_version", lazy="select"
    )


class TrialSite(Base):
    """Association between a trial and a participating site."""

    __tablename__ = "trial_sites"

    trial_site_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    trial_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("trials.trial_id"), nullable=False)
    site_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("sites.site_id"), nullable=False)
    site_trial_status: Mapped[str] = mapped_column(String(20), nullable=False, default="planned")
    created_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)

    # relationships
    trial: Mapped["Trial"] = relationship("Trial", back_populates="trial_sites", lazy="select")


class TrialDocument(Base):
    """Protocol document or registry record associated with a trial version."""

    __tablename__ = "trial_documents"

    trial_document_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    trial_version_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("trial_versions.trial_version_id"), nullable=False)
    document_type: Mapped[str] = mapped_column(String(30), nullable=False, default="protocol")
    document_title: Mapped[str] = mapped_column(String(300), nullable=False)
    document_text: Mapped[str] = mapped_column(Text, nullable=False)
    source_uri: Mapped[Optional[str]] = mapped_column(String(800), nullable=True)
    content_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    uploaded_by_user_id: Mapped[Optional[int]] = mapped_column(BigInteger, ForeignKey("users.user_id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)

    # relationships
    trial_version: Mapped["TrialVersion"] = relationship("TrialVersion", back_populates="documents", lazy="select")
    sections: Mapped[list["TrialDocumentSection"]] = relationship(
        "TrialDocumentSection", back_populates="trial_document", lazy="select"
    )


class TrialDocumentSection(Base):
    """Parsed section of a trial document (inclusion, exclusion, background, etc.)."""

    __tablename__ = "trial_document_sections"

    trial_document_section_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    trial_document_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("trial_documents.trial_document_id"), nullable=False)
    section_type: Mapped[str] = mapped_column(String(20), nullable=False, default="other")
    section_heading: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    section_text: Mapped[str] = mapped_column(Text, nullable=False)
    section_order: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)

    # relationships
    trial_document: Mapped["TrialDocument"] = relationship("TrialDocument", back_populates="sections", lazy="select")
    eligibility_criteria: Mapped[list["EligibilityCriterion"]] = relationship(
        "EligibilityCriterion", back_populates="trial_document_section", lazy="select"
    )


class EligibilityCriterion(Base):
    """Single inclusion or exclusion criterion extracted from a trial protocol section."""

    __tablename__ = "eligibility_criteria"

    eligibility_criterion_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    trial_version_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("trial_versions.trial_version_id"), nullable=False)
    trial_document_section_id: Mapped[Optional[int]] = mapped_column(
        BigInteger, ForeignKey("trial_document_sections.trial_document_section_id"), nullable=True
    )
    criterion_order: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    polarity: Mapped[str] = mapped_column(String(15), nullable=False)
    criterion_type: Mapped[str] = mapped_column(String(30), nullable=False, default="other")
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    review_status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    reviewed_by_user_id: Mapped[Optional[int]] = mapped_column(BigInteger, ForeignKey("users.user_id"), nullable=True)
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DATETIME, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)

    # relationships
    trial_version: Mapped["TrialVersion"] = relationship("TrialVersion", back_populates="eligibility_criteria", lazy="select")
    trial_document_section: Mapped[Optional["TrialDocumentSection"]] = relationship(
        "TrialDocumentSection", back_populates="eligibility_criteria", lazy="select"
    )
    rules: Mapped[list["CriterionRule"]] = relationship("CriterionRule", back_populates="eligibility_criterion", lazy="select")
    concepts: Mapped[list["CriterionConcept"]] = relationship(
        "CriterionConcept", back_populates="eligibility_criterion", lazy="select"
    )


class CriterionRule(Base):
    """Structured, machine-evaluable rule derived from an eligibility criterion."""

    __tablename__ = "criterion_rules"

    criterion_rule_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    eligibility_criterion_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("eligibility_criteria.eligibility_criterion_id"), nullable=False
    )
    concept_id: Mapped[Optional[int]] = mapped_column(BigInteger, ForeignKey("concepts.concept_id"), nullable=True)
    rule_type: Mapped[str] = mapped_column(String(30), nullable=False)
    operator_symbol: Mapped[str] = mapped_column(String(10), nullable=False, default="unknown")
    value_number: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 6), nullable=True)
    value_number_high: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 6), nullable=True)
    value_text: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    unit: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    lookback_days: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    logic_group: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    structured_rule: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    confidence_score: Mapped[Decimal] = mapped_column(Numeric(5, 4), nullable=False, default=Decimal("1.0000"))
    created_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)

    # relationships
    eligibility_criterion: Mapped["EligibilityCriterion"] = relationship(
        "EligibilityCriterion", back_populates="rules", lazy="select"
    )


class CriterionConcept(Base):
    """Clinical concept extracted from an eligibility criterion (NLP, manual, or rule-based)."""

    __tablename__ = "criterion_concepts"

    criterion_concept_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    eligibility_criterion_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("eligibility_criteria.eligibility_criterion_id"), nullable=False
    )
    concept_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("concepts.concept_id"), nullable=False)
    mention_text: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    extraction_method: Mapped[str] = mapped_column(String(20), nullable=False, default="nlp")
    confidence_score: Mapped[Decimal] = mapped_column(Numeric(5, 4), nullable=False, default=Decimal("1.0000"))
    created_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)

    # relationships
    eligibility_criterion: Mapped["EligibilityCriterion"] = relationship(
        "EligibilityCriterion", back_populates="concepts", lazy="select"
    )
