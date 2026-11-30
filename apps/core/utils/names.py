"""Name normalization utilities used across teams, players, and sync matching."""

import re
import unicodedata

STOP_WORDS_RE = re.compile(r"\b(fc|sc|cf|ac|club|al|el)\b", re.IGNORECASE)
NON_ALNUM_RE = re.compile(r"[^\w\s]", re.UNICODE)
WHITESPACE_RE = re.compile(r"\s+")


def normalize_name(value: str) -> str:
    """Return a normalized lowercase string suitable for fuzzy entity matching."""
    if not value:
        return ""
    decomposed = unicodedata.normalize("NFKD", value)
    without_diacritics = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    lowered = without_diacritics.lower().replace("-", " ")
    cleaned = NON_ALNUM_RE.sub(" ", lowered)
    without_stops = STOP_WORDS_RE.sub(" ", cleaned)
    return WHITESPACE_RE.sub(" ", without_stops).strip()
