"""Fast 60-second live match pulse covering 100% of matches via LiveScore + SofaScore + smart clock sync."""

import os
import threading
import time
from contextlib import suppress
from datetime import timedelta

from django.core.cache import cache
from django.db import OperationalError, close_old_connections
from django.utils import timezone

from apps.matches.models import Match
from apps.sync.matching.similarity import name_similarity
from apps.sync.providers.base import ProviderError
from apps.sync.providers.livescore import LiveScoreProvider
from apps.sync.providers.sofascore import SofaScoreProvider
from apps.sync.services.livescore_apply import apply_livescore_incidents
from apps.sync.services.sofascore_apply import _match_teams_score, sync_match_from_sofascore
from apps.teams.services.squad_enrich import clean_club_name

LIVE_PULSE_COOLDOWN_SECONDS = 60
STALE_LIVE_MINUTES = 135

_PULSE_LOCK = threading.Lock()
_LAST_PULSE_MONOTONIC = 0.0
_PULSE_IN_FLIGHT = False


def close_stale_live_matches() -> int:
    """Auto-finish LIVE/HALFTIME matches older than 2h15m and reset bogus future LIVE matches to SCHEDULED."""
    now = timezone.now()
    closed = Match.objects.filter(
        status__in=[Match.StatusChoices.LIVE, Match.StatusChoices.HALFTIME],
        kickoff_at__lt=now - timedelta(minutes=STALE_LIVE_MINUTES),
    ).update(status=Match.StatusChoices.FINISHED, minute=90, clock_display="FT", updated_at=now)
    Match.objects.filter(
        status__in=[Match.StatusChoices.LIVE, Match.StatusChoices.HALFTIME],
        kickoff_at__gt=now + timedelta(minutes=30),
    ).update(status=Match.StatusChoices.SCHEDULED, minute=None, clock_display="", updated_at=now)
    return closed


def _sync_estimated_clock(match: Match) -> bool:
    """Fallback clock progression from kickoff_at when neither LiveScore nor SofaScore covers a minor league."""
    now = timezone.now()
    elapsed = int((now - match.kickoff_at).total_seconds() // 60)
    if elapsed < 0:
        return False
    if elapsed >= STALE_LIVE_MINUTES:
        match.status, match.minute, match.clock_display = Match.StatusChoices.FINISHED, 90, "FT"
    elif 47 <= elapsed <= 60:
        match.status, match.minute, match.clock_display = Match.StatusChoices.HALFTIME, 45, "HT"
    elif elapsed < 47:
        m_val = min(45, max(1, elapsed))
        clk = f"45+{elapsed - 45}'" if elapsed > 45 else f"{m_val}'"
        match.status, match.minute, match.clock_display = Match.StatusChoices.LIVE, m_val, clk
    else:
        raw_2nd = 45 + (elapsed - 60)
        if raw_2nd > 90:
            match.status, match.minute, match.clock_display = Match.StatusChoices.LIVE, 90, f"90+{min(12, raw_2nd - 90)}'"
        else:
            match.status, match.minute, match.clock_display = Match.StatusChoices.LIVE, raw_2nd, f"{raw_2nd}'"
    match.save(update_fields=["status", "minute", "clock_display", "updated_at"])
    return True


def _team_sim(db_name: str, api_name: str) -> float:
    a, b = clean_club_name(db_name).lower(), clean_club_name(api_name).lower()
    if a and b and (a in b or b in a) and min(len(a), len(b)) >= 5:
        return 92.0
    return max(name_similarity(db_name, api_name), name_similarity(a, b))


def _match_livescore_event(match: Match, ls_events: list[dict]) -> dict | None:
    best, best_sc = None, 0.0
    for ev in ls_events:
        sc = min(_team_sim(match.home_team.name, ev["home"]), _team_sim(match.away_team.name, ev["away"]))
        if sc > best_sc:
            best_sc, best = sc, ev
    return best if best and best_sc >= 70.0 else None


def _fetch_livescore_live_and_today(ls: LiveScoreProvider) -> list[dict]:
    """Fetch BOTH live feed AND today's date feed so active minutes + newly finished (FT/AET/AP) all sync."""
    by_eid: dict[str, dict] = {}
    today_str = timezone.now().strftime("%Y%m%d")
    with suppress(ProviderError):
        for ev in LiveScoreProvider.parse_live_events(ls.fetch_matches_by_date(today_str)):
            if ev.get("eid"):
                by_eid[ev["eid"]] = ev
    with suppress(ProviderError):
        for ev in LiveScoreProvider.parse_live_events(ls.fetch_live_matches()):
            if ev.get("eid"):
                by_eid[ev["eid"]] = ev
    return list(by_eid.values())


def _apply_livescore_header_and_events(provider: LiveScoreProvider, match: Match, ev: dict) -> tuple[bool, int]:
    dirty = False
    if match.status != ev["status"]:
        match.status = ev["status"]
        dirty = True
    if ev["minute"] is not None and match.minute != ev["minute"]:
        match.minute = ev["minute"]
        dirty = True
    clk = ev.get("clock_display") or ""
    if clk and match.clock_display != clk:
        match.clock_display = clk
        dirty = True
    if ev["home_score"] is not None and match.home_score != ev["home_score"]:
        match.home_score = ev["home_score"]
        dirty = True
    if ev["away_score"] is not None and match.away_score != ev["away_score"]:
        match.away_score = ev["away_score"]
        dirty = True
    if dirty:
        match.save(update_fields=["status", "minute", "clock_display", "home_score", "away_score", "updated_at"])

    ev_added = 0
    if ev.get("eid") and (ev["status"] in ("live", "halftime") or dirty):
        with suppress(ProviderError):
            ev_added = apply_livescore_incidents(match, provider.fetch_match_incidents(ev["eid"]))
    return dirty, ev_added


def refresh_single_match_live(match: Match) -> dict[str, int]:
    """Refresh live clock, score, ALL goals/cards/subs, lineups & stats via SofaScore + LiveScore."""
    sofa_res = sync_match_from_sofascore(match)
    res = {k: sofa_res.get(k, 0) for k in ("score", "lineups", "events", "stats")}

    ls = LiveScoreProvider()
    ls_matched = _match_livescore_event(match, _fetch_livescore_live_and_today(ls))
    if ls_matched:
        changed, ev_added = _apply_livescore_header_and_events(ls, match, ls_matched)
        if changed:
            res["score"] = 1
        res["events"] += ev_added
    elif match.is_live_now and not res["score"] and _sync_estimated_clock(match):
        res["score"] = 1

    if any(res.values()):
        cache.delete("dashboard_sidebar_stats_v1")
    return res


def _pulse_livescore_and_sofascore() -> tuple[int, int]:
    """Sync ALL active/recent matches: LiveScore first, then SofaScore for unmatched, then fallback clock."""
    now = timezone.now()
    window_matches = list(
        Match.objects.select_related("home_team", "away_team", "league").filter(
            kickoff_at__gte=now - timedelta(hours=5),
            kickoff_at__lte=now + timedelta(hours=1),
        )
    )
    if not window_matches:
        return 0, 0

    updated, events_added = 0, 0
    ls = LiveScoreProvider()
    ls_events = _fetch_livescore_live_and_today(ls)
    unmatched_live: list[Match] = []

    for m in window_matches:
        if ev := _match_livescore_event(m, ls_events):
            changed, ev_n = _apply_livescore_header_and_events(ls, m, ev)
            if changed or ev_n:
                updated += 1
                events_added += ev_n
        elif m.is_live_now:
            unmatched_live.append(m)

    if unmatched_live:
        sofa_by_id: dict[str, dict] = {}
        sofa_list: list[dict] = []
        with suppress(ProviderError):
            sofa_list = SofaScoreProvider().fetch_live_events().get("events") or []
            sofa_by_id = {str(e.get("id")): e for e in sofa_list if e.get("id")}
        for m in unmatched_live:
            ev = sofa_by_id.get(str(m.sofascore_id or "")) or next(
                (e for e in sofa_list if _match_teams_score(m, e) >= 72.0), None
            )
            if ev:
                s_res = sync_match_from_sofascore(m, event=ev)
                if any(s_res.values()):
                    updated += 1
                    events_added += s_res.get("events", 0)
            else:
                s_res = sync_match_from_sofascore(m) if m.sofascore_id else {}
                if any(s_res.values()):
                    updated += 1
                    events_added += s_res.get("events", 0)
                elif _sync_estimated_clock(m):
                    updated += 1

    if updated or events_added:
        cache.delete("dashboard_sidebar_stats_v1")
    from apps.portal.live_trace import trace_box

    trace_box(
        "LIVE PULSE (60s)",
        f"LiveScore ({len(ls_events)} feed) + SofaScore ({len(unmatched_live)} fallback)",
        [f"Window={len(window_matches)} | Updated={updated} | New events={events_added}"],
        color="magenta",
    )
    return updated, events_added


def run_live_matches_pulse(force: bool = False) -> dict[str, int]:
    """Refresh live clocks, scores, events, and close stale matches (throttled to 1x/60s)."""
    global _LAST_PULSE_MONOTONIC, _PULSE_IN_FLIGHT
    now_mono = time.monotonic()
    with _PULSE_LOCK:
        if _PULSE_IN_FLIGHT:
            return {"skipped": 1}
        if not force and (now_mono - _LAST_PULSE_MONOTONIC) < LIVE_PULSE_COOLDOWN_SECONDS:
            return {"throttled": 1}
        _PULSE_IN_FLIGHT = True
        _LAST_PULSE_MONOTONIC = now_mono

    stats = {"closed_stale": 0, "updated_matches": 0, "events_added": 0}
    try:
        stats["closed_stale"] = close_stale_live_matches()
        upd, ev_n = _pulse_livescore_and_sofascore()
        stats["updated_matches"] = upd
        stats["events_added"] = ev_n
    finally:
        with _PULSE_LOCK:
            _PULSE_IN_FLIGHT = False
    return stats


def trigger_live_pulse_async() -> None:
    """Trigger the 60s live pulse without blocking page load."""
    if os.environ.get("PYTEST_CURRENT_TEST"):
        return
    now_mono = time.monotonic()
    if (now_mono - _LAST_PULSE_MONOTONIC) < LIVE_PULSE_COOLDOWN_SECONDS or _PULSE_IN_FLIGHT:
        return
    if os.environ.get("VERCEL"):
        close_stale_live_matches()
        return

    def _bg() -> None:
        close_old_connections()
        with suppress(OperationalError):
            run_live_matches_pulse(force=False)
        close_old_connections()

    threading.Thread(target=_bg, name="live-match-pulse", daemon=True).start()
