"""Similarity scoring backed by rapidfuzz."""

from rapidfuzz import fuzz

from apps.core.utils.names import normalize_name

MATCH_THRESHOLD = 85.0
PENDING_THRESHOLD = 70.0


def name_similarity(left: str, right: str) -> float:
    """Return 0..100 fuzzy similarity score between two normalized names."""
    a = normalize_name(left)
    b = normalize_name(right)
    if not a or not b:
        return 0.0
    if a == b:
        return 100.0
    return float(max(fuzz.token_sort_ratio(a, b), fuzz.partial_ratio(a, b) * 0.92))
