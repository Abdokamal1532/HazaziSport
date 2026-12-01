"""Fast 1-minute live match pulse: ESPN + SofaScore (lineups/incidents/stats) + LiveScore fallback + API-Football."""

import os
import threading
import time
from datetime import timedelta
from typing import Any

from django.db import OperationalError, close_old_connections, transaction
from django.utils import timezone

from apps.matches.models import Match
from apps.sync.mappers import espn as espn_mapper
from apps.sync.matching.resolver import resolve_match
from apps.sync.matching.similarity import name_similarity
from apps.sync.providers.api_football import ApiFootballProvider
from apps.sync.providers.base import ProviderError
from apps.sync.providers.espn import ESPNProvider
from apps.sync.providers.livescore import LiveScoreProvider
from apps.sync.providers.sofascore import SofaScoreProvider
from apps.sync.quota import QuotaExceededError, get_usage
from apps.sync.services.espn_summary import apply_espn_summary
from apps.sync.services.lineup_apply import apply_events_with_subst, apply_lineups
from apps.sync.services.sofascore_apply import _match_teams_score, sync_match_from_sofascore
from apps.teams.services.squad_enrich import clean_club_name

LIVE_PULSE_COOLDOWN_SECONDS = 60
STALE_LIVE_HOURS = 3.5

_PULSE_LOCK = threading.Lock()
_LAST_PULSE_MONOTONIC = 0.0
_PULSE_IN_FLIGHT = False

PULSE_ESPN_SLUGS = (
    "ksa.1", "egy.1", "eng.1", "esp.1", "ita.1",
    "ger.1", "fra.1", "uefa.champions", "caf.champions", "afc.champions",
)


def close_stale_live_matches() -> int:
    """Mark any LIVE/HALFTIME match older than 3.5 hours since kickoff as FINISHED."""
    cutoff = timezone.now() - timedelta(hours=STALE_LIVE_HOURS)
    return Match.objects.filter(
        status__in=[Match.StatusChoices.LIVE, Match.StatusChoices.HALFTIME],
        kickoff_at__lt=cutoff,
    ).update(status=Match.StatusChoices.FINISHED, minute=90, updated_at=timezone.now())


def _update_match_header_from_espn_summary(match: Match, raw: dict[str, Any]) -> None:
    comps = ((raw.get("header") or {}).get("competitions") or [])
    if not comps:
        return
    comp = comps[0]
    status_obj = comp.get("status") or {}
    state = ((status_obj.get("type") or {}).get("state") or "").lower()
    desc = ((status_obj.get("type") or {}).get("description") or "").lower()
    clock = str(status_obj.get("displayClock") or "").replace("'", "").split("+")[0].strip()
    dirty: list[str] = []
    if state == "in":
        new_st = Match.StatusChoices.HALFTIME if ("halftime" in desc or "half-time" in desc or desc == "ht") else Match.StatusChoices.LIVE
        if match.status != new_st:
            match.status = new_st
            dirty.append("status")
        if clock.isdigit() and match.minute != int(clock):
            match.minute = int(clock)
            dirty.append("minute")
    elif state == "post" and match.status != Match.StatusChoices.FINISHED:
        match.status = Match.StatusChoices.FINISHED
        match.minute = 90
        dirty.extend(["status", "minute"])
    for c in comp.get("competitors") or []:
        sc = str(c.get("score") or "").strip()
        if not sc.isdigit():
            continue
        if c.get("homeAway") == "home" and match.home_score != int(sc):
            match.home_score = int(sc)
            dirty.append("home_score")
        elif c.get("homeAway") == "away" and match.away_score != int(sc):
            match.away_score = int(sc)
            dirty.append("away_score")
    if dirty:
        dirty.append("updated_at")
        match.save(update_fields=list(dict.fromkeys(dirty)))


def refresh_single_match_live(match: Match) -> dict[str, int]:
    """Refresh score, minute, goals, subs, lineups & stats: ESPN -> SofaScore -> API-Football."""
    res = {"score": 0, "lineups": 0, "events": 0, "stats": 0}

    # 1) ESPN /summary (free, ultra-fast for ESPN-linked matches)
    if match.espn_id and match.league and match.league.espn_id:
        espn = ESPNProvider()
        espn.max_retries = 1
        espn.timeout_seconds = 6.0
        try:
            raw = espn.fetch_summary(match.league.espn_id, match.espn_id)
        except ProviderError:
            raw = {}
        if raw:
            _update_match_header_from_espn_summary(match, raw)
            res["score"] = 1
            res.update(apply_espn_summary(match, raw))
            if res["lineups"] or res["events"] or res["stats"]:
                return res

    # 2) SofaScore (free worldwide: lineups + incidents/goals/subs + full statistics)
    sofa_res = sync_match_from_sofascore(match)
    for k in ("score", "lineups", "events", "stats"):
        res[k] = max(res[k], sofa_res.get(k, 0))
    if res["lineups"] or res["events"] or res["stats"]:
        return res

    # 3) API-Football (with automatic multi-key rotation if quota remains)
    if match.api_football_id:
        used, lim, _ = get_usage("api_football")
        if used < max(1, lim - 5):
            af = ApiFootballProvider()
            af.max_retries = 1
            af.timeout_seconds = 6.0
            try:
                ev_raw = af.fetch_events(match.api_football_id)
                res["events"] = apply_events_with_subst(match, ev_raw.get("response") or [])
                if not match.has_lineups:
                    lu_raw = af.fetch_lineups(match.api_football_id)
                    res["lineups"] = apply_lineups(match, lu_raw.get("response") or [])
            except (ProviderError, QuotaExceededError):
                pass
    return res


def _pulse_sofascore_and_livescore_fallback() -> int:
    """Sync live scores, goals, subs, lineups & stats via SofaScore; fallback to LiveScore."""
    now = timezone.now()
    window_matches = list(
        Match.objects.select_related("home_team", "away_team", "league").filter(
            kickoff_at__gte=now - timedelta(hours=4),
            kickoff_at__lte=now + timedelta(hours=1),
        )
    )
    if not window_matches:
        return 0

    updated = 0
    try:
        sofa_events = SofaScoreProvider().fetch_live_events().get("events") or []
    except ProviderError:
        sofa_events = []

    if sofa_events:
        for m in window_matches:
            for ev in sofa_events:
                if _match_teams_score(m, ev) >= 72.0:
                    sync_match_from_sofascore(m, event=ev)
                    updated += 1
                    break
        return updated

    # Fallback: LiveScore public feed via httpx when SofaScore is unavailable
    try:
        ls_events = LiveScoreProvider.parse_live_events(LiveScoreProvider().fetch_live_matches())
    except ProviderError:
        return 0
    for m in window_matches:
        h_clean, a_clean = clean_club_name(m.home_team.name), clean_club_name(m.away_team.name)
        for ev in ls_events:
            h_sc = max(name_similarity(m.home_team.name, ev["home"]), name_similarity(h_clean, clean_club_name(ev["home"])))
            a_sc = max(name_similarity(m.away_team.name, ev["away"]), name_similarity(a_clean, clean_club_name(ev["away"])))
            if min(h_sc, a_sc) < 72.0:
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
    return updated


def run_live_matches_pulse(force: bool = False) -> dict[str, int]:
    """Refresh live scores, goals, substitutions, lineups & stats (throttled to 1x/60s)."""
    global _LAST_PULSE_MONOTONIC, _PULSE_IN_FLIGHT
    now_mono = time.monotonic()
    with _PULSE_LOCK:
        if _PULSE_IN_FLIGHT:
            return {"skipped": 1}
        if not force and (now_mono - _LAST_PULSE_MONOTONIC) < LIVE_PULSE_COOLDOWN_SECONDS:
            return {"throttled": 1}
        _PULSE_IN_FLIGHT = True
        _LAST_PULSE_MONOTONIC = now_mono

    stats = {"closed_stale": 0, "updated_matches": 0, "updated_summaries": 0}
    try:
        stats["closed_stale"] = close_stale_live_matches()
        espn = ESPNProvider()
        espn.max_retries = 1
        espn.timeout_seconds = 5.0
        live_espn: list[Match] = []
        for slug in PULSE_ESPN_SLUGS:
            try:
                raw = espn.fetch_scoreboard(slug)
            except ProviderError:
                continue
            for dto in espn_mapper.map_scoreboard(raw, slug):
                if dto.status not in ("live", "halftime", "finished"):
                    continue
                with transaction.atomic():
                    match, pend = resolve_match(dto)
                    if match and not pend:
                        stats["updated_matches"] += 1
                        if match.status in (Match.StatusChoices.LIVE, Match.StatusChoices.HALFTIME):
                            live_espn.append(match)
        for m in live_espn[:8]:
            refresh_single_match_live(m)
            stats["updated_summaries"] += 1
        stats["updated_summaries"] += _pulse_sofascore_and_livescore_fallback()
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
        try:
            run_live_matches_pulse(force=False)
        except OperationalError:
            pass
        finally:
            close_old_connections()

    threading.Thread(target=_bg, name="live-match-pulse", daemon=True).start()
