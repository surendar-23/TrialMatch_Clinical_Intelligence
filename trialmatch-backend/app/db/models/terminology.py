"""Terminology ORM models: code_systems, concepts, concept_mappings, unit_mappings."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import BigInteger, ForeignKey, String, JSON, DATETIME, Numeric
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class CodeSystem(Base):
    """Clinical coding system (e.g., SNOMED CT, LOINC, RxNorm, ICD-10)."""

    __tablename__ = "code_systems"

    code_system_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    system_code: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    system_name: Mapped[str] = mapped_column(String(160), nullable=False)
    version_label: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    uri: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)

    # relationships
    concepts: Mapped[list["Concept"]] = relationship("Concept", back_populates="code_system", lazy="select")


class Concept(Base):
    """Normalized clinical concept belonging to a coding system."""

    __tablename__ = "concepts"

    concept_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    code_system_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("code_systems.code_system_id"), nullable=False)
    concept_code: Mapped[str] = mapped_column(String(120), nullable=False)
    preferred_label: Mapped[str] = mapped_column(String(300), nullable=False)
    concept_type: Mapped[str] = mapped_column(String(40), nullable=False, default="other")
    synonyms: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    is_active: Mapped[bool] = mapped_column(BigInteger, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)

    # relationships
    code_system: Mapped["CodeSystem"] = relationship("CodeSystem", back_populates="concepts", lazy="select")
    source_mappings: Mapped[list["ConceptMapping"]] = relationship(
        "ConceptMapping", foreign_keys="ConceptMapping.source_concept_id", back_populates="source_concept", lazy="select"
    )
    target_mappings: Mapped[list["ConceptMapping"]] = relationship(
        "ConceptMapping", foreign_keys="ConceptMapping.target_concept_id", back_populates="target_concept", lazy="select"
    )
    unit_mappings: Mapped[list["UnitMapping"]] = relationship("UnitMapping", back_populates="concept", lazy="select")


class ConceptMapping(Base):
    """Cross-system or intra-system equivalence mapping between two concepts."""

    __tablename__ = "concept_mappings"

    concept_mapping_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    source_concept_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("concepts.concept_id"), nullable=False)
    target_concept_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("concepts.concept_id"), nullable=False)
    mapping_type: Mapped[str] = mapped_column(String(20), nullable=False, default="related")
    confidence_score: Mapped[Decimal] = mapped_column(Numeric(5, 4), nullable=False, default=Decimal("1.0000"))
    created_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)

    # relationships
    source_concept: Mapped["Concept"] = relationship(
        "Concept", foreign_keys=[source_concept_id], back_populates="source_mappings", lazy="select"
    )
    target_concept: Mapped["Concept"] = relationship(
        "Concept", foreign_keys=[target_concept_id], back_populates="target_mappings", lazy="select"
    )


class UnitMapping(Base):
    """Unit conversion rule (multiplier + offset) optionally scoped to a concept."""

    __tablename__ = "unit_mappings"

    unit_mapping_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    concept_id: Mapped[Optional[int]] = mapped_column(BigInteger, ForeignKey("concepts.concept_id"), nullable=True)
    from_unit: Mapped[str] = mapped_column(String(80), nullable=False)
    to_unit: Mapped[str] = mapped_column(String(80), nullable=False)
    multiplier: Mapped[Decimal] = mapped_column(Numeric(18, 8), nullable=False, default=Decimal("1.00000000"))
    offset_value: Mapped[Decimal] = mapped_column(Numeric(18, 8), nullable=False, default=Decimal("0.00000000"))
    created_at: Mapped[datetime] = mapped_column(DATETIME, nullable=False)

    # relationships
    concept: Mapped[Optional["Concept"]] = relationship("Concept", back_populates="unit_mappings", lazy="select")
