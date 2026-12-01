"""Club name normalization helper used for matching teams across SofaScore and LiveScore."""

import re

CLUB_NOISE_RE = re.compile(
    r"(?:^|\s)(?:1\.|\.1|FSV|FC|SC|SV|VfB|VfL|TSG|RB|AC|AS|CF|CD|UD|SS|US|RC|OGC|OSC|SSC|AFC)(?=\s|$)",
    re.IGNORECASE,
)


def clean_club_name(name: str) -> str:
    """Strip common European/German prefixes/suffixes: '1. FSV Mainz 05' -> 'Mainz 05'."""
    cleaned = CLUB_NOISE_RE.sub(" ", name or "")
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .-")
    return cleaned or (name or "").strip()
