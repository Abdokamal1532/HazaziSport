"""Fast 1-minute live match pulse: closes stale LIVE matches & refreshes scores, goals, subs, lineups & stats."""

import os
import threading
import time
from datetime import timedelta
from typing import Any

from django.db import close_old_connections, transaction
from django.utils import timezone

from apps.matches.models import Match
from apps.sync.mappers import espn as espn_mapper
from apps.sync.matching.resolver import resolve_match
from apps.sync.providers.api_football import ApiFootballProvider
from apps.sync.providers.base import ProviderError
from apps.sync.providers.espn import ESPNProvider
from apps.sync.quota import QuotaExceededError, get_usage
from apps.sync.services.espn_summary import apply_espn_summary
from apps.sync.services.lineup_apply import apply_events_with_subst, apply_lineups

LIVE_PULSE_COOLDOWN_SECONDS = 60
STALE_LIVE_HOURS = 3.5

_PULSE_LOCK = threading.Lock()
_LAST_PULSE_MONOTONIC = 0.0
_PULSE_IN_FLIGHT = False

# Core active ESPN leagues checked on every live pulse (free, 0 daily cap)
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


def refresh_single_match_live(match: Match) -> dict[str, int]:
    """Fetch latest score, minute, goals, substitutions, lineups & stats for one match."""
    res = {"score": 0, "lineups": 0, "events": 0, "stats": 0}
    if match.espn_id and match.league and match.league.espn_id:
        espn = ESPNProvider()
        espn.max_retries = 0
        espn.timeout_seconds = 6.0
        try:
            raw = espn.fetch_event_summary(match.league.espn_id, match.espn_id)
        except ProviderError:
            raw = {}
        if raw:
            _update_match_header_from_espn_summary(match, raw)
            res["score"] = 1
            summary_res = apply_espn_summary(match, raw)
            res.update(summary_res)
            return res

    if match.api_football_id:
        used, lim, _ = get_usage("api_football")
        if used < max(1, lim - 5):
            af = ApiFootballProvider()
            af.max_retries = 0
            af.timeout_seconds = 6.0
            try:
                ev_raw = af.fetch_fixture_events(match.api_football_id)
                res["events"] = apply_events_with_subst(match, ev_raw.get("response") or [])
                if not match.has_lineups:
                    lu_raw = af.fetch_fixture_lineups(match.api_football_id)
                    res["lineups"] = apply_lineups(match, lu_raw.get("response") or [])
            except (ProviderError, QuotaExceededError):
                pass
    return res


def _update_match_header_from_espn_summary(match: Match, raw: dict[str, Any]) -> None:
    """Sync live score, minute & status from ESPN /summary header block."""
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
        new_status = Match.StatusChoices.HALFTIME if "half" in desc else Match.StatusChoices.LIVE
        if match.status != new_status:
            match.status = new_status
            dirty.append("status")
        if clock.isdigit() and match.minute != int(clock):
            match.minute = int(clock)
            dirty.append("minute")
    elif state == "post" and match.status != Match.StatusChoices.FINISHED:
        match.status = Match.StatusChoices.FINISHED
        match.minute = 90
        dirty.extend(["status", "minute"])

    for c in comp.get("competitors") or []:
        score_txt = str(c.get("score") or "").strip()
        if not score_txt.isdigit():
            continue
        val = int(score_txt)
        if c.get("homeAway") == "home" and match.home_score != val:
            match.home_score = val
            dirty.append("home_score")
        elif c.get("homeAway") == "away" and match.away_score != val:
            match.away_score = val
            dirty.append("away_score")

    if dirty:
        dirty.append("updated_at")
        match.save(update_fields=list(dict.fromkeys(dirty)))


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
        espn.max_retries = 0
        espn.timeout_seconds = 5.0

        # Refresh live/today scoreboards from ESPN (free, unlimited)
        live_espn_matches: list[Match] = []
        for slug in PULSE_ESPN_SLUGS:
            try:
                raw = espn.fetch_scoreboard(slug)
            except ProviderError:
                continue
            dtos = espn_mapper.map_scoreboard(raw, slug)
            for dto in dtos:
                if dto.status not in ("live", "halftime", "finished"):
                    continue
                with transaction.atomic():
                    match, pend = resolve_match(dto)
                    if match and not pend:
                        stats["updated_matches"] += 1
                        if match.status in (Match.StatusChoices.LIVE, Match.StatusChoices.HALFTIME):
                            live_espn_matches.append(match)

        # Pull full goals, substitutions, lineups & stats for every currently LIVE match
        seen_ids: set[int] = set()
        for m in live_espn_matches[:10]:
            if m.pk in seen_ids:
                continue
            seen_ids.add(m.pk)
            refresh_single_match_live(m)
            stats["updated_summaries"] += 1
    finally:
        with _PULSE_LOCK:
            _PULSE_IN_FLIGHT = False
    return stats


def trigger_live_pulse_async() -> None:
    """Trigger the 60s live pulse without blocking the page load (sync-fast on Vercel, thread locally)."""
    if os.environ.get("PYTEST_CURRENT_TEST"):
        return
    now_mono = time.monotonic()
    if (now_mono - _LAST_PULSE_MONOTONIC) < LIVE_PULSE_COOLDOWN_SECONDS or _PULSE_IN_FLIGHT:
        return
    if os.environ.get("VERCEL"):
        close_stale_live_matches()
        return

    def _bg() -> None:
        from django.db import OperationalError

        close_old_connections()
        try:
            run_live_matches_pulse(force=False)
        except OperationalError:
            pass
        finally:
            close_old_connections()

    threading.Thread(target=_bg, name="live-match-pulse", daemon=True).start()
