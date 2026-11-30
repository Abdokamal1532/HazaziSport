"""Single Source of Truth priority matrix (Section 3.3)."""

from typing import Any

PRIORITIES: dict[str, list[str]] = {
    "teams": ["thesportsdb", "sportmonks", "football_data", "api_football", "espn"],
    "players": ["thesportsdb", "sportmonks", "api_football"],
    "major_matches": ["football_data", "sportmonks", "api_football"],
    "arab_matches": ["espn", "api_football", "sportmonks"],
    "world_matches": ["api_football", "sportmonks"],
    "standings": ["football_data", "sportmonks", "espn", "api_football"],
    "lineups_events": ["api_football", "sportmonks"],
}

SOURCE_MATRIX_ROWS: list[dict[str, str]] = [
    {"data_type": "الأندية والشعارات والملاعب", "order": "TheSportsDB ← Sportmonks ← المصادر الأخرى"},
    {"data_type": "اللاعبون وصورهم", "order": "TheSportsDB ← Sportmonks"},
    {"data_type": "مباريات ونتائج البطولات الـ 12 الكبرى", "order": "Football-Data ← Sportmonks ← API-Football"},
    {"data_type": "مباريات الدوريات العربية", "order": "ESPN ← API-Football"},
    {"data_type": "مباريات باقي العالم", "order": "API-Football ← Sportmonks (ضمن تغطية الخطة)"},
    {"data_type": "جدول الترتيب", "order": "Football-Data ← Sportmonks ← ESPN ← إعادة حساب"},
    {"data_type": "التشكيلة وخطة اللعب والأحداث والتبديلات", "order": "API-Football ← Sportmonks"},
]


def _rank(entity_key: str, provider: str) -> int:
    chain = PRIORITIES.get(entity_key, [])
    return chain.index(provider) if provider in chain else 99


def can_write_field(
    entity_key: str,
    current_source: str,
    incoming_provider: str,
    field_name: str,
    locked_fields: list[str] | None,
    current_value: Any,
) -> bool:
    """Enforce write policy: Manual lock > Higher priority > Fill empty fields only."""
    if locked_fields and field_name in locked_fields:
        return False
    if current_source == "manual" and current_value not in (None, "", []):
        return False
    if current_value in (None, "", []):
        return True
    return _rank(entity_key, incoming_provider) <= _rank(entity_key, current_source)
