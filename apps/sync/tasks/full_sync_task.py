"""Three independent scheduled sync pipelines (Fast Matches, Smart Pre-Match Lineups, Catalog)."""

from collections.abc import Callable
from typing import Any

from apps.sync.providers.base import ProviderError
from apps.sync.quota import QuotaExceededError
from apps.sync.tasks import (
    api_football_tasks,
    espn_squads,
    espn_tasks,
    football_data_squads,
    football_data_tasks,
    thesportsdb_full,
)

Progress = Callable[..., None] | None
Stage = tuple[str, Callable[..., dict[str, Any]]]

# 1. Fast Pipeline (every 3-5 mins): Free unlimited/high-quota Matches, Scores & Standings (no API-Football burn!)
FAST_MATCHES_PIPELINE: list[Stage] = [
    ("Football-Data: المباريات والنتائج", football_data_tasks.run_fetch_fixtures),
    ("Football-Data: جداول الترتيب", football_data_tasks.run_fetch_standings),
    ("ESPN: الدوريات والمباريات العربية والعالمية", espn_tasks.run_fetch_fixtures),
]

# 2. Smart Pipeline (every 10 mins): Official Pre-Match Lineups (within 60 mins) & Live Events
SMART_LINEUPS_PIPELINE: list[Stage] = [
    ("API-Football: التشكيلات الرسمية قبل الانطلاق بـ 60 دقيقة", api_football_tasks.run_fetch_upcoming_lineups),
    ("API-Football: الأحداث المباشرة وتحديث التبديلات", api_football_tasks.run_fetch_live_events),
]

# 3. Catalog Pipeline (bi-weekly/monthly or manual background): Clubs, Venues, Players & Photos
CATALOG_PIPELINE: list[Stage] = [
    ("ESPN: كل فرق ولاعبي العالم (22 دوري سريع ومجاني)", espn_squads.run_fetch_all_teams_and_players),
    ("Football-Data: جميع الأندية وقوائم اللاعبين الكاملة", football_data_squads.run_fetch_all_teams_and_players),
    ("TheSportsDB: الكتالوج والصور والملاعب (المراحل 1–3)", thesportsdb_full.run_full_sync),
]


def _run_pipeline(
    name: str,
    pipeline: list[Stage],
    on_progress: Progress = None,
) -> dict[str, Any]:
    total_created, total_updated, total_pending = 0, 0, 0
    samples: list[dict[str, str]] = []
    stages = len(pipeline)

    for idx, (label, fn) in enumerate(pipeline, start=1):
        base_pct = int(((idx - 1) / stages) * 95)
        span_pct = max(5, int(95 / stages))
        if on_progress:
            on_progress(
                max(2, base_pct),
                f"{name} ({idx}/{stages}): {label}...",
                f"▶ بدء المرحلة {idx}/{stages}: {label}",
                total_created,
                total_updated,
            )

        def _stage_progress(
            sub_pct: int,
            step: str,
            log_line: str = "",
            c: int | None = None,
            u: int | None = None,
            _base: int = base_pct,
            _span: int = span_pct,
            _idx: int = idx,
            _tc: int = total_created,
            _tu: int = total_updated,
        ) -> None:
            if on_progress:
                overall = min(98, _base + int((sub_pct / 100.0) * _span))
                on_progress(overall, f"({_idx}/{stages}) {step}", log_line, _tc + (c or 0), _tu + (u or 0))

        try:
            res = fn(None, on_progress=_stage_progress)
            total_created += int(res.get("created", 0))
            total_updated += int(res.get("updated", 0))
            total_pending += int(res.get("pending", 0))
            for s in res.get("samples", []):
                if len(samples) < 25:
                    samples.append(s)
            if on_progress:
                on_progress(
                    min(98, base_pct + span_pct),
                    f"اكتملت المرحلة ({idx}/{stages}): {label}",
                    f"✔ {label}: +{res.get('created', 0)} جديد · ↻ {res.get('updated', 0)} محدَّث",
                    total_created,
                    total_updated,
                )
        except (ProviderError, QuotaExceededError) as exc:
            msg = exc.ui_message if isinstance(exc, ProviderError) else str(exc)
            if on_progress:
                on_progress(
                    min(98, base_pct + span_pct),
                    f"تنبيه ({idx}/{stages}): {msg}",
                    f"⚠ تخطي {label}: {msg}",
                    total_created,
                    total_updated,
                )

    return {
        "created": total_created,
        "updated": total_updated,
        "pending": total_pending,
        "description": f"اكتملت {name}: +{total_created} جديد و ↻ {total_updated} محدَّث.",
        "samples": samples,
    }


def run_fast_matches_sync(params: dict[str, Any] | None = None, on_progress: Progress = None) -> dict[str, Any]:
    from apps.sync.services.live_pulse import close_stale_live_matches

    close_stale_live_matches()
    return _run_pipeline("المهمة السريعة (المباريات والترتيب)", FAST_MATCHES_PIPELINE, on_progress)


def run_smart_lineups_sync(params: dict[str, Any] | None = None, on_progress: Progress = None) -> dict[str, Any]:
    return _run_pipeline("المهمة الذكية (التشكيلات والأحداث)", SMART_LINEUPS_PIPELINE, on_progress)


def run_catalog_sync(params: dict[str, Any] | None = None, on_progress: Progress = None) -> dict[str, Any]:
    return _run_pipeline("مهمة الكتالوج (الأندية واللاعبون والصور)", CATALOG_PIPELINE, on_progress)


def run_full_sync(params: dict[str, Any] | None = None, on_progress: Progress = None) -> dict[str, Any]:
    """Combined 1-click run executing Fast Matches -> Smart Lineups -> Catalog in order."""
    return _run_pipeline(
        "المزامنة الشاملة",
        FAST_MATCHES_PIPELINE + SMART_LINEUPS_PIPELINE + CATALOG_PIPELINE,
        on_progress,
    )
