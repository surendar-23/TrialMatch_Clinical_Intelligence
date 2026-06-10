"""scoring.py — Aggregate per-criterion evaluation results into a match score.

Produces a 0-100 composite score and an overall eligibility status.
The function is purely deterministic: identical inputs always produce identical
outputs — no randomness, no timestamps, no external calls.
"""

from __future__ import annotations

from typing import Literal

from app.services.matching.rule_evaluator import EvaluationResult

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_EXCLUSION_PENALTY: float = 30.0  # score penalty per exclusion hit
_UNKNOWN_REVIEW_THRESHOLD: float = 0.4  # fraction of unknowns that triggers needs_review

OverallStatus = Literal["eligible", "partial", "needs_review", "excluded"]


# ---------------------------------------------------------------------------
# Public function
# ---------------------------------------------------------------------------


def compute_match_score(
    evaluations: list[EvaluationResult],
    polarities: list[str],
) -> dict:
    """Compute a match score and overall eligibility status from criterion evaluations.

    Iterates over every (evaluation, polarity) pair, tallies inclusion pass
    counts, exclusion hits, and unknown / missing data counts, then derives
    a 0-100 score and an OverallStatus label.

    Scoring formula::

        raw_score = (inclusion_pass_count / inclusion_total_count) * 100
                    - (exclusion_hit_count * _EXCLUSION_PENALTY)
        match_score = max(0.0, min(100.0, raw_score))

    Status rules (evaluated in priority order):
        1. Any exclusion criterion result='passed' → "excluded"
        2. unknown_fraction > _UNKNOWN_REVIEW_THRESHOLD → "needs_review"
        3. inclusion_pass_count == inclusion_total_count (and >0) → "eligible"
        4. inclusion_pass_count > 0 → "partial"
        5. Fallback → "needs_review"

    Args:
        evaluations: List of EvaluationResult dicts (one per criterion_rule).
        polarities: Parallel list of polarity strings ('inclusion' | 'exclusion')
                    matching each evaluation by index.

    Returns:
        A dict with keys: match_score, overall_status, inclusion_pass_count,
        inclusion_total_count, exclusion_hit_count, missing_data_count.

    Raises:
        ValueError: If evaluations and polarities have different lengths.
    """
    if len(evaluations) != len(polarities):
        raise ValueError(
            f"evaluations (len={len(evaluations)}) and polarities "
            f"(len={len(polarities)}) must be the same length"
        )

    inclusion_total = 0
    inclusion_passed = 0
    exclusion_hit = 0
    missing_data = 0
    total = len(evaluations)

    for eval_result, polarity in zip(evaluations, polarities):
        result = eval_result["result"]
        pol = (polarity or "inclusion").strip().lower()

        if result == "unknown":
            missing_data += 1
            continue

        if result == "not_applicable":
            continue

        if pol == "inclusion":
            inclusion_total += 1
            if result == "passed":
                inclusion_passed += 1

        elif pol == "exclusion":
            if result == "passed":
                exclusion_hit += 1

    # --- Determine overall_status ---
    overall_status: OverallStatus

    if exclusion_hit > 0:
        overall_status = "excluded"
    else:
        unknown_fraction = missing_data / total if total > 0 else 0.0
        if unknown_fraction > _UNKNOWN_REVIEW_THRESHOLD:
            overall_status = "needs_review"
        elif inclusion_total > 0 and inclusion_passed == inclusion_total:
            overall_status = "eligible"
        elif inclusion_passed > 0:
            overall_status = "partial"
        else:
            overall_status = "needs_review"

    # --- Compute score ---
    if inclusion_total > 0:
        raw_score = (inclusion_passed / inclusion_total) * 100.0
    else:
        raw_score = 0.0

    raw_score -= exclusion_hit * _EXCLUSION_PENALTY
    match_score = round(max(0.0, min(100.0, raw_score)), 2)

    return {
        "match_score": match_score,
        "overall_status": overall_status,
        "inclusion_pass_count": inclusion_passed,
        "inclusion_total_count": inclusion_total,
        "exclusion_hit_count": exclusion_hit,
        "missing_data_count": missing_data,
    }
