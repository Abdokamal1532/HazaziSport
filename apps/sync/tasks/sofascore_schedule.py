"""Strict cadence background tasks: 25s live scores, 60s live details, twice-per-match lineups, 30m schedule."""

from collections.abc import Callable
from contextlib import suppress
from datetime import timedelta
from typing import Any

from django.utils import timezone

from apps.matches.models import Match
from apps.sync.matching.similarity import name_similarity
from apps.sync.providers.base import ProviderError
from apps.sync.providers.livescore import LiveScoreProvider
from apps.sync.providers.sofascore import SofaScoreProvider
from apps.sync.services.live_pulse import close_stale_live_matches, refresh_single_match_live
from apps.sync.services.sofascore_apply import (
    _match_teams_score,
    apply_sofascore_header,
    sync_match_from_sofascore,
)
from apps.sync.tasks.sofascore_bootstrap import sync_sofascore_live_and_scheduled
from apps.teams.services.squad_enrich import clean_club_name


def run_livescore_60s(params: dict[str, Any] | None = None, on_progress: Callable[..., None] | None = None) -> dict[str, Any]:
    """Scheduled every 60s: LiveScore Public API live scores, minutes, halftime & auto-finish detection."""
    closed = close_stale_live_matches()
    now = timezone.now()
    window = list(
        Match.objects.select_related("home_team", "away_team", "league").filter(
            kickoff_at__gte=now - timedelta(hours=4), kickoff_at__lte=now + timedelta(minutes=30)
        )
    )
    ls_events = LiveScoreProvider.parse_live_events(LiveScoreProvider().fetch_live_matches())
    updated, finished_now = 0, 0
    matched_live_ids: set[int] = set()
    samples: list[dict[str, str]] = []

    for m in window:
        hc, ac = clean_club_name(m.home_team.name), clean_club_name(m.away_team.name)
        for ev in ls_events:
            hs = max(name_similarity(m.home_team.name, ev["home"]), name_similarity(hc, clean_club_name(ev["home"])))
            as_ = max(name_similarity(m.away_team.name, ev["away"]), name_similarity(ac, clean_club_name(ev["away"])))
            if min(hs, as_) < 72.0:
                continue
            m.status = ev["status"]
            if ev["minute"] is not None:
                m.minute = ev["minute"]
            if ev["home_score"] is not None:
                m.home_score = ev["home_score"]
            if ev["away_score"] is not None:
                m.away_score = ev["away_score"]
            m.save(update_fields=["status", "minute", "home_score", "away_score", "updated_at"])
            updated += 1
            if m.status in (Match.StatusChoices.LIVE, Match.StatusChoices.HALFTIME):
                matched_live_ids.add(m.pk)
            elif m.status == Match.StatusChoices.FINISHED:
                finished_now += 1
            if len(samples) < 15:
                samples.append({"type": f"LiveScore ({m.get_status_display()})", "title": f"{m.home_team} {m.home_score or 0}-{m.away_score or 0} {m.away_team}", "meta": f"د {m.minute or 0}'"})
            break

    # Auto-finish matches that started > 115m ago and disappeared from LiveScore's live feed
    finish_cutoff = now - timedelta(minutes=115)
    for m in window:
        if m.status in (Match.StatusChoices.LIVE, Match.StatusChoices.HALFTIME) and m.pk not in matched_live_ids and m.kickoff_at < finish_cutoff:
            m.status, m.minute = Match.StatusChoices.FINISHED, 90
            m.save(update_fields=["status", "minute", "updated_at"])
            finished_now += 1

    return {
        "created": 0, "updated": updated + finished_now + closed, "pending": 0,
        "description": f"LiveScore (كل 60 ثانية): {len(ls_events)} مباراة حية عالمياً · ↻ {updated} محدّثة · 🏁 {finished_now + closed} انتهت.",
        "samples": samples,
    }


def run_live_scores_25s(params: dict[str, Any] | None = None, on_progress: Callable[..., None] | None = None) -> dict[str, Any]:
    """Every 60-70s: update live scores, minutes & status worldwide via LiveScore + SofaScore /events/live."""
    closed = close_stale_live_matches()
    now = timezone.now()
    window = list(
        Match.objects.select_related("home_team", "away_team", "league").filter(
            kickoff_at__gte=now - timedelta(hours=4), kickoff_at__lte=now + timedelta(minutes=30)
        )
    )
    updated = 0
    ls_events: list[dict[str, Any]] = []
    with suppress(ProviderError):
        ls_events = LiveScoreProvider.parse_live_events(LiveScoreProvider().fetch_live_matches())
    for m in window:
        hc, ac = clean_club_name(m.home_team.name), clean_club_name(m.away_team.name)
        for ev in ls_events:
            hs = max(name_similarity(m.home_team.name, ev["home"]), name_similarity(hc, clean_club_name(ev["home"])))
            as_ = max(name_similarity(m.away_team.name, ev["away"]), name_similarity(ac, clean_club_name(ev["away"])))
            if min(hs, as_) < 72.0:
                continue
            m.status = ev["status"]
            if ev["minute"] is not None:
                m.minute = ev["minute"]
            if ev["home_score"] is not None:
                m.home_score = ev["home_score"]
            if ev["away_score"] is not None:
                m.away_score = ev["away_score"]
            m.save(update_fields=["status", "minute", "home_score", "away_score", "updated_at"])
            updated += 1
            break

    sofa_events: list[dict[str, Any]] = []
    with suppress(ProviderError):
        sofa_events = SofaScoreProvider().fetch_live_events().get("events") or []
    for m in window:
        for ev in sofa_events:
            if (m.sofascore_id and str(ev.get("id")) == m.sofascore_id) or _match_teams_score(m, ev) >= 72.0:
                if apply_sofascore_header(m, ev):
                    updated += 1
                break
    return {"created": 0, "updated": updated, "pending": 0, "description": f"تحديث النتائج الحية (25s): ↻ {updated} · إغلاق قديم: {closed}"}


def run_live_details_60s(params: dict[str, Any] | None = None, on_progress: Callable[..., None] | None = None) -> dict[str, Any]:
    """Every 60s ONLY when LIVE matches exist: update /incidents + /statistics + /graph (no lineup re-fetch!)."""
    live_qs = list(
        Match.objects.select_related("home_team", "away_team", "league").filter(
            status__in=[Match.StatusChoices.LIVE, Match.StatusChoices.HALFTIME]
        )[:15]
    )
    if not live_qs:
        return {"created": 0, "updated": 0, "pending": 0, "description": "لا توجد مباريات مباشرة حالياً (0 طلبات)."}
    updated = 0
    for m in live_qs:
        res = sync_match_from_sofascore(m, include_lineups=False)
        if not (res["events"] or res["stats"] or res["graph"]):
            res = refresh_single_match_live(m)
        if any(res.values()):
            updated += 1
    return {"created": 0, "updated": updated, "pending": 0, "description": f"تحديث الأحداث والإحصائيات والزخم (60s): {updated}/{len(live_qs)} مباراة لايف."}


def run_prematch_lineups_twice(params: dict[str, Any] | None = None, on_progress: Callable[..., None] | None = None) -> dict[str, Any]:
    """Fetch /lineups ONLY twice per match: 45m before kickoff (not has_lineups) and once at kickoff (minute <= 5)."""
    now = timezone.now()
    prematch = list(
        Match.objects.select_related("home_team", "away_team", "league").filter(
            status=Match.StatusChoices.SCHEDULED, has_lineups=False,
            kickoff_at__gte=now, kickoff_at__lte=now + timedelta(minutes=50),
        )[:12]
    )
    kickoff_refresh = list(
        Match.objects.select_related("home_team", "away_team", "league").filter(
            status=Match.StatusChoices.LIVE, minute__lte=5,
        ).exclude(lineups_updated_at__gte=now - timedelta(minutes=10))[:12]
    )
    updated = 0
    for m in prematch + kickoff_refresh:
        res = sync_match_from_sofascore(m, include_lineups=True)
        if res.get("lineups"):
            updated += 1
    return {"created": 0, "updated": updated, "pending": 0, "description": f"تحديث التشكيلات الرسمية (قبل 45د / عند البداية): {updated} مباراة."}


def run_scheduled_30m(params: dict[str, Any] | None = None, on_progress: Callable[..., None] | None = None) -> dict[str, Any]:
    """Every 30 minutes: refresh today & tomorrow scheduled matches."""
    created, updated = sync_sofascore_live_and_scheduled(SofaScoreProvider(), max_live_details=6)
    return {"created": created, "updated": updated, "pending": 0, "description": f"تحديث جدول مباريات اليوم والغد (30m): +{created} جديد · ↻ {updated} محدَّث."}
