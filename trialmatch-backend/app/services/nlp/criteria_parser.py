"""High-level orchestrator for parsing trial eligibility criteria via Claude.

Flow:
1. Load ``trial_document_sections`` (inclusion + exclusion) for the trial version.
2. Split each section's text into individual criterion sentences.
3. For each sentence, call :class:`~app.services.nlp.claude_client.ClaudeClient`
   to obtain a structured parse.
4. Validate the parse with :func:`~app.services.nlp.validators.validate_parsed_criterion`.
5. Insert rows into ``eligibility_criteria`` and ``criterion_rules``.
6. Record a ``trial.parse`` audit event.
7. Return the list of parsed criterion dicts.
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any

import structlog
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NLPParseError
from app.services.audit.logger import record_event
from app.services.nlp.claude_client import ClaudeClient
from app.services.nlp.validators import validate_parsed_criterion

__all__ = ["parse_trial_criteria"]

logger = structlog.get_logger(__name__)

# Criteria are delimited by one of:
#   - a numbered list item    (e.g. "1." / "1)" / "(1)")
#   - a lettered list item    (e.g. "a." / "a)")
#   - a bullet character      (-, *, •, –, —)
#   - a newline followed by a capital letter that begins a new sentence
_CRITERION_SPLIT_RE = re.compile(
    r"""
    (?:
        (?:^|\n)\s*               # start of line
        (?:
            \(?\d{1,3}[\.\)]\s+   # numbered: 1. / 1) / (1)
            | \(?[a-zA-Z][\.\)]\s+ # lettered: a. / a) / (a)
            | [-*•–—]\s+           # bullet
        )
    )
    """,
    re.VERBOSE,
)

# Maximum number of characters for a single criterion sentence before we
# consider it potentially compound and flag it.
_MAX_CRITERION_CHARS = 600


def _split_section_text(section_text: str) -> list[str]:
    """Split a raw section blob into individual criterion strings.

    The function first attempts to split on structured list markers.  If no
    list markers are found, it falls back to splitting on sentence-ending
    punctuation followed by a newline.

    Args:
        section_text: The full text of one section (e.g. all inclusion
            criteria).

    Returns:
        A list of non-empty criterion strings.
    """
    # Try structured list splitting.
    parts = _CRITERION_SPLIT_RE.split(section_text)
    candidates = [p.strip() for p in parts if p.strip()]

    # If no structure was found, fall back to line-by-line splitting.
    if len(candidates) <= 1:
        candidates = [
            line.strip()
            for line in section_text.splitlines()
            if line.strip()
        ]

    # Remove very short fragments (headers, single words) and blank strings.
    return [c for c in candidates if len(c) > 10]


def _criterion_hash(text: str) -> str:
    """Return a short SHA-256 prefix for log correlation (no PHI in logs).

    Args:
        text: The criterion sentence.

    Returns:
        First 16 hex characters of the SHA-256 digest.
    """
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


async def parse_trial_criteria(
    db: AsyncSession,
    trial_version_id: int,
    trial_document_id: int,
    model_version_id: int,
    audit_actor_user_id: int | None = None,
) -> list[dict[str, Any]]:
    """Parse all eligibility criteria for a trial version using Claude.

    Loads inclusion and exclusion sections from ``trial_document_sections``,
    splits each section into individual criterion sentences, calls Claude to
    parse each sentence, validates the output, and persists the results to
    ``eligibility_criteria`` and ``criterion_rules``.

    Args:
        db: An active async SQLAlchemy session.
        trial_version_id: FK into ``trial_versions`` — identifies which version
            of the trial protocol is being parsed.
        trial_document_id: FK into ``trial_documents`` — the source document
            whose sections are loaded.
        model_version_id: FK into ``model_versions`` — records which NLP model
            configuration produced this parse run.
        audit_actor_user_id: Optional user ID of the person / service that
            triggered the parse, used in the audit log.

    Returns:
        A list of parsed criterion dicts, each conforming to the
        :class:`~app.services.nlp.validators.ParsedCriterion` schema.

    Raises:
        sqlalchemy.exc.SQLAlchemyError: On any unrecoverable database error.
    """
    log = logger.bind(
        trial_version_id=trial_version_id,
        trial_document_id=trial_document_id,
        model_version_id=model_version_id,
    )

    # ---------------------------------------------------------------------- #
    # 1. Load trial_document_sections for inclusion + exclusion               #
    # ---------------------------------------------------------------------- #
    sections_result = await db.execute(
        text(
            """
            SELECT
                trial_document_section_id,
                section_type,
                section_text,
                section_order
            FROM trial_document_sections
            WHERE trial_document_id = :trial_document_id
              AND section_type IN ('inclusion', 'exclusion')
            ORDER BY section_order ASC
            """
        ),
        {"trial_document_id": trial_document_id},
    )
    sections = sections_result.fetchall()

    if not sections:
        log.warning("criteria_parser.no_sections_found")
        return []

    log.info("criteria_parser.sections_loaded", section_count=len(sections))

    # ---------------------------------------------------------------------- #
    # 2. Split sections into criterion sentences                               #
    # ---------------------------------------------------------------------- #
    client = ClaudeClient()
    results: list[dict[str, Any]] = []
    attempted_count = 0
    parser_failure_count = 0
    validation_failure_count = 0
    criterion_order = 0

    for section_row in sections:
        section_id: int = section_row[0]
        section_type: str = section_row[1]
        section_text: str = section_row[2]

        sentences = _split_section_text(section_text)
        log.info(
            "criteria_parser.section_split",
            section_id=section_id,
            section_type=section_type,
            sentence_count=len(sentences),
        )

        for sentence in sentences:
            attempted_count += 1
            criterion_order += 1
            c_hash = _criterion_hash(sentence)
            c_log = log.bind(
                criterion_order=criterion_order,
                criterion_hash=c_hash,  # No raw text — PHI-safe
            )

            # ---------------------------------------------------------------- #
            # 3. Call Claude                                                    #
            # ---------------------------------------------------------------- #
            try:
                parsed_dict = await client.parse_criterion(
                    db=db,
                    criterion_text=sentence,
                    trial_version_id=trial_version_id,
                    model_version_id=model_version_id,
                )
            except Exception:
                parser_failure_count += 1
                c_log.exception("criteria_parser.claude_call_failed")
                continue  # Skip this sentence; do not halt the whole run.

            # ---------------------------------------------------------------- #
            # 4. Validate                                                       #
            # ---------------------------------------------------------------- #
            try:
                parsed = validate_parsed_criterion(parsed_dict)
            except ValidationError:
                validation_failure_count += 1
                c_log.exception("criteria_parser.validation_failed")
                continue

            c_log.info(
                "criteria_parser.criterion_parsed",
                polarity=parsed.polarity,
                criterion_type=parsed.criterion_type,
                rule_type=parsed.rule.rule_type,
                confidence=parsed.confidence_score,
                needs_review=parsed.needs_review,
            )

            # ---------------------------------------------------------------- #
            # 5a. Insert into eligibility_criteria                             #
            # ---------------------------------------------------------------- #
            review_status = "needs_review" if parsed.needs_review else "draft"

            ec_result = await db.execute(
                text(
                    """
                    INSERT INTO eligibility_criteria (
                        trial_version_id,
                        trial_document_section_id,
                        criterion_order,
                        polarity,
                        criterion_type,
                        raw_text,
                        normalized_text,
                        review_status
                    ) VALUES (
                        :trial_version_id,
                        :section_id,
                        :criterion_order,
                        :polarity,
                        :criterion_type,
                        :raw_text,
                        :normalized_text,
                        :review_status
                    )
                    """
                ),
                {
                    "trial_version_id": trial_version_id,
                    "section_id": section_id,
                    "criterion_order": criterion_order,
                    "polarity": parsed.polarity,
                    "criterion_type": parsed.criterion_type,
                    "raw_text": parsed.raw_text,
                    "normalized_text": parsed.normalized_text,
                    "review_status": review_status,
                },
            )
            await db.flush()
            eligibility_criterion_id: int = ec_result.lastrowid  # type: ignore[assignment]

            # ---------------------------------------------------------------- #
            # 5b. Insert into criterion_rules                                  #
            # ---------------------------------------------------------------- #
            rule = parsed.rule
            structured_rule_json = json.dumps(
                {
                    "rule_type": rule.rule_type,
                    "operator_symbol": rule.operator_symbol,
                    "value_number": rule.value_number,
                    "value_number_high": rule.value_number_high,
                    "value_text": rule.value_text,
                    "unit": rule.unit,
                    "lookback_days": rule.lookback_days,
                    "concept_code": rule.concept_code,
                    "concept_system": rule.concept_system,
                    "logic_group": rule.logic_group,
                },
                separators=(",", ":"),
            )

            await db.execute(
                text(
                    """
                    INSERT INTO criterion_rules (
                        eligibility_criterion_id,
                        rule_type,
                        operator_symbol,
                        value_number,
                        value_number_high,
                        value_text,
                        unit,
                        lookback_days,
                        logic_group,
                        structured_rule,
                        confidence_score
                    ) VALUES (
                        :eligibility_criterion_id,
                        :rule_type,
                        :operator_symbol,
                        :value_number,
                        :value_number_high,
                        :value_text,
                        :unit,
                        :lookback_days,
                        :logic_group,
                        :structured_rule,
                        :confidence_score
                    )
                    """
                ),
                {
                    "eligibility_criterion_id": eligibility_criterion_id,
                    "rule_type": rule.rule_type,
                    "operator_symbol": rule.operator_symbol,
                    "value_number": rule.value_number,
                    "value_number_high": rule.value_number_high,
                    "value_text": rule.value_text,
                    "unit": rule.unit,
                    "lookback_days": rule.lookback_days,
                    "logic_group": rule.logic_group,
                    "structured_rule": structured_rule_json,
                    "confidence_score": min(max(parsed.confidence_score, 0.0), 1.0),
                },
            )

            await db.flush()

            # Append the raw dict (not the Pydantic model) to results.
            results.append(parsed_dict)

    if attempted_count > 0 and not results:
        raise NLPParseError(
            "No eligibility criteria could be parsed. Check Claude CLI availability, "
            "prompt output, and parser validation errors.",
            trial_version_id=trial_version_id,
            trial_document_id=trial_document_id,
            model_version_id=model_version_id,
            criteria_attempted=attempted_count,
            parser_failures=parser_failure_count,
            validation_failures=validation_failure_count,
        )

    # ---------------------------------------------------------------------- #
    # 6. Commit and write audit event                                         #
    # ---------------------------------------------------------------------- #
    await db.commit()

    await record_event(
        db=db,
        actor_user_id=audit_actor_user_id,
        actor_type="worker" if audit_actor_user_id is None else "user",
        action="trial.parse",
        entity_type="trial_version",
        entity_id=trial_version_id,
        summary=(
            f"Parsed {len(results)} eligibility criteria for trial version "
            f"{trial_version_id} from document {trial_document_id}."
        ),
        new_values={
            "criteria_parsed": len(results),
            "trial_document_id": trial_document_id,
            "model_version_id": model_version_id,
        },
        metadata={
            "model_version_id": model_version_id,
            "trial_document_id": trial_document_id,
        },
    )
    await db.commit()

    log.info(
        "criteria_parser.complete",
        criteria_parsed=len(results),
    )

    return results
