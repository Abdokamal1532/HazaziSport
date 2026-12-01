"""Centralized rate limits and minimum job intervals for all sports providers."""

from django.conf import settings

_af_cfg = settings.SPORTS_PROVIDERS.get("api_football", {})
_af_key_count = max(1, len({k.strip() for k in [str(_af_cfg.get("api_key") or ""), *(_af_cfg.get("api_keys") or [])] if k.strip()}))

PROVIDER_LIMITS: dict[str, dict[str, int | str]] = {
    "api_football": {
        "limit": 100 * _af_key_count,
        "window": "day",
        "reserve_for_lineups": 20,
        "min_interval_seconds": 300,
        "plan_label": f"مجاني ({100 * _af_key_count} طلب/يوم · {_af_key_count} مفتاح)",
    },
    "football_data": {
        "limit": 10,
        "window": "minute",
        "min_interval_seconds": 600,
        "plan_label": "مجاني (10 طلبات/دقيقة)",
    },
    "thesportsdb": {
        "limit": 30,
        "window": "minute",
        "min_interval_seconds": 3600,
        "plan_label": "مجاني (مفتاح 123)",
    },
    "espn": {
        "limit": 60,
        "window": "minute",
        "min_interval_seconds": 60,
        "plan_label": "عام (مع Cache وحذر)",
    },
    "sofascore": {
        "limit": 120,
        "window": "minute",
        "min_interval_seconds": 60,
        "plan_label": "مجاني عالمي (تشكيلات + أحداث + إحصائيات)",
    },
    "livescore": {
        "limit": 120,
        "window": "minute",
        "min_interval_seconds": 60,
        "plan_label": "احتياطي مجاني سريع (نتائج مباشرة)",
    },
    "sportmonks": {
        "limit": int(
            settings.SPORTS_PROVIDERS.get("sportmonks", {}).get("rate_limit_per_hour", 180)
        ),
        "window": "hour",
        "per_entity": 1,
        "min_interval_seconds": 600,
        "plan_label": "حسب تغطية الخطة (Per Entity)",
    },
}

CIRCUIT_BREAKER_THRESHOLD = 5
