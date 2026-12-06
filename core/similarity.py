"""
core/similarity.py — RapidFuzz-based fuzzy matching helpers.
Used by the categorizer and rule engine.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from rapidfuzz import fuzz, process, utils

from core.config import settings
from core.logger import get_logger

log = get_logger("similarity")


def normalize_text(text: str) -> str:
    """Uppercase and strip common noise words for better matching."""
    text = text.upper().strip()
    # Remove common prefixes that pollute matching
    noise = [
        "UPI/", "NEFT/", "IMPS/", "RTGS/", "INB/", "POS/",
        "ATM/", "NACH/", "ACH/", "ECS/",
    ]
    for prefix in noise:
        if text.startswith(prefix):
            text = text[len(prefix):]
            break
    return utils.default_process(text)


def score(query: str, candidate: str, method: str = "WRatio") -> float:
    """Return a 0–100 similarity score between two strings."""
    scorer = getattr(fuzz, method, fuzz.WRatio)
    return scorer(normalize_text(query), normalize_text(candidate))


def get_best_match(
    query: str,
    candidates: List[str],
    threshold: int = settings.fuzzy_threshold,
    method: str = settings.fuzzy_algorithm,
) -> Optional[Tuple[str, float]]:
    """
    Find the best match for *query* among *candidates*.

    Returns (best_match, score) if above threshold, else None.
    """
    if not candidates or not query:
        return None

    scorer = getattr(fuzz, method, fuzz.WRatio)
    result = process.extractOne(
        normalize_text(query),
        [normalize_text(c) for c in candidates],
        scorer=scorer,
    )
    if result and result[1] >= threshold:
        idx = result[2]
        return candidates[idx], result[1]
    return None


def batch_score(
    query: str,
    candidates: List[str],
    threshold: int = settings.fuzzy_threshold,
    method: str = settings.fuzzy_algorithm,
    limit: int = 5,
) -> List[Tuple[str, float]]:
    """
    Return top-N matches above threshold sorted by score descending.
    """
    if not candidates or not query:
        return []

    scorer = getattr(fuzz, method, fuzz.WRatio)
    results = process.extract(
        normalize_text(query),
        [normalize_text(c) for c in candidates],
        scorer=scorer,
        limit=limit,
    )
    return [
        (candidates[r[2]], r[1])
        for r in results
        if r[1] >= threshold
    ]


def find_matching_merchant(
    description: str,
    merchant_keys: List[str],
    threshold: int = settings.fuzzy_threshold,
) -> Optional[str]:
    """
    Given a transaction description, find the closest stored merchant key.
    Returns the merchant key string if found, else None.
    """
    result = get_best_match(description, merchant_keys, threshold=threshold)
    if result:
        matched_normalized, sc = result
        # Map back to original key
        for key in merchant_keys:
            if normalize_text(key) == matched_normalized or key == matched_normalized:
                log.debug("Fuzzy match: '%s' → '%s' (score=%.1f)", description, key, sc)
                return key
    return None
