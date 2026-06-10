"""Pydantic v2 validators for Claude NLP parser outputs.

Validates the structured JSON returned by Claude's ``parse_eligibility_criterion``
tool call against strict schemas before any database writes occur.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, ValidationError

__all__ = [
    "ParsedCriterionRule",
    "ParsedCriterion",
    "validate_parsed_criterion",
]


class ParsedCriterionRule(BaseModel):
    """Structured, machine-evaluable rule extracted from one criterion sentence.

    Attributes:
        rule_type: Semantic category of the rule (e.g. ``min_age``, ``lab_threshold``).
        operator_symbol: Comparison operator for programmatic evaluation.
        value_number: Primary numeric threshold, or ``None`` when not applicable.
        value_number_high: Upper bound for ``between`` ranges, otherwise ``None``.
        value_text: Text concept name when the value is non-numeric, or ``None``.
        unit: Unit of measure (e.g. ``"years"``, ``"%"``, ``"mg/dL"``), or ``None``.
        lookback_days: How many calendar days back to search patient records, or
            ``None`` when no time window is specified.
        concept_code: Ontology code (SNOMED, LOINC, RxNorm, ICD-10), or ``None``
            when unknown or not applicable.
        concept_system: Ontology name that owns *concept_code*, or ``None``.
        logic_group: Optional label used to group related rules in compound criteria
            (e.g. ``"hepatic_function"``), or ``None``.
    """

    rule_type: Literal[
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
    operator_symbol: Literal[
        "=",
        "!=",
        ">",
        ">=",
        "<",
        "<=",
        "between",
        "contains",
        "present",
        "absent",
        "unknown",
    ]
    value_number: float | None = None
    value_number_high: float | None = None
    value_text: str | None = None
    unit: str | None = None
    lookback_days: int | None = None
    concept_code: str | None = None
    concept_system: str | None = None
    logic_group: str | None = None


class ParsedCriterion(BaseModel):
    """Full parsed representation of a single eligibility criterion sentence.

    Attributes:
        polarity: ``"inclusion"`` if meeting this criterion qualifies the patient;
            ``"exclusion"`` if it disqualifies them.
        criterion_type: Clinical category of the criterion.
        raw_text: The original criterion sentence, copied verbatim from the source
            document.
        normalized_text: Plain-English restatement suitable for display to
            non-specialists.
        rule: The single, computable rule extracted from this criterion.
        confidence_score: Model's self-reported confidence in the parse, in [0, 1].
        needs_review: ``True`` when the criterion is ambiguous, compound, or when
            *confidence_score* is below 0.5.
    """

    polarity: Literal["inclusion", "exclusion"]
    criterion_type: Literal[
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
    raw_text: str
    normalized_text: str
    rule: ParsedCriterionRule
    confidence_score: float = Field(ge=0.0, le=1.0)
    needs_review: bool = False


def validate_parsed_criterion(raw: dict) -> ParsedCriterion:
    """Validate a raw model-output dictionary against :class:`ParsedCriterion`.

    Args:
        raw: The dictionary produced by deserialising Claude's tool-call input.

    Returns:
        A fully validated :class:`ParsedCriterion` instance.

    Raises:
        pydantic.ValidationError: If *raw* does not conform to the schema.
    """
    return ParsedCriterion.model_validate(raw)
