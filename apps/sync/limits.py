"""Centralized rate limits and minimum job intervals for all 5 sports providers."""

from django.conf import settings

PROVIDER_LIMITS: dict[str, dict[str, int | str]] = {
    "api_football": {
        "limit": 100,
        "window": "day",
        "reserve_for_lineups": 20,
        "min_interval_seconds": 300,
        "plan_label": "مجاني (100 طلب/يوم)",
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
