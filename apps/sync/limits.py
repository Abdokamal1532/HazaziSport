"""Centralized rate limits and minimum job intervals for SofaScore & LiveScore."""

PROVIDER_LIMITS: dict[str, dict[str, int | str]] = {
    "sofascore": {
        "limit": 120,
        "window": "minute",
        "min_interval_seconds": 60,
        "plan_label": "محلي شامل (دوريات + فرق + لاعبين + ترتيب + أرشيف 15 سنة)",
    },
    "livescore": {
        "limit": 180,
        "window": "minute",
        "min_interval_seconds": 60,
        "plan_label": "مجدول كل 60 ثانية (نتائج مباشرة + دقائق + انتهاء تلقائي)",
    },
}

CIRCUIT_BREAKER_THRESHOLD = 5
