"""On-Demand Auto-Enrich: non-blocking check helpers + background fetch & persist to Neon."""

import time
from datetime import timedelta

from django.core.cache import cache
from django.utils import timezone

from apps.matches.models import Match
from apps.portal.live_trace import trace_box
from apps.sync.providers.sofascore import SofaScoreProvider
from apps.sync.services.sofascore_apply import sync_match_from_sofascore
from apps.sync.tasks.sofascore_bootstrap import (
    _sync_team_squad_sofascore,
    _upsert_team_full,
)
from apps.sync.tasks.sofascore_team_extra import sync_team_extras_sofascore, team_needs_extras
from apps.teams.models import Team

_LOCK_TTL = 300  # 5 minutes per entity so concurrent visitors never duplicate requests


def match_needs_enrich(match: Match) -> bool:
    """Pure, instant check (0 HTTP calls) whether a match is missing lineups/stats."""
    if not match.sofascore_id:
        return False
    if match.status in (Match.StatusChoices.POSTPONED, Match.StatusChoices.CANCELLED):
        return False
    if match.status == Match.StatusChoices.SCHEDULED:
        if not match.kickoff_at or match.kickoff_at > timezone.now() + timedelta(minutes=60):
            return False
        return not match.has_lineups
    return not (match.has_lineups and bool(match.stats))


def team_needs_enrich(team: Team, current_player_count: int) -> bool:
    """Pure, instant check (0 HTTP calls) whether a team is missing venue/coach/founded or squad."""
    if not team.sofascore_id or not str(team.sofascore_id).isdigit():
        return False
    need_detail = (
        team.venue_id is None
        or not (team.coach_name or "").strip()
        or team.founded is None
    )
    return need_detail or current_player_count < 5 or team_needs_extras(team)


def maybe_enrich_match(match: Match) -> bool:
    """Auto-fetch missing lineups, stats & events for a match once (called asynchronously)."""
    t0 = time.perf_counter()
    label = f"Match #{match.pk} ({match.home_team_id} vs {match.away_team_id}) | status={match.status} | sofascore_id={match.sofascore_id or 'NONE'}"
    if not match_needs_enrich(match):
        trace_box(
            "ENRICH MATCH",
            "SKIPPED (No external API called)",
            [label, f"has_lineups={match.has_lineups} | has_stats={bool(match.stats)} | reason=Already enriched or not in window"],
            color="dim",
        )
        return False
    if not cache.add(f"portal:on_demand:match:{match.pk}", 1, _LOCK_TTL):
        trace_box(
            "ENRICH MATCH",
            "SKIPPED (5-min Cooldown Lock)",
            [label, "reason=Recently attempted within last 5 minutes"],
            color="yellow",
        )
        return False
    try:
        res = sync_match_from_sofascore(match, include_lineups=True)
        ms = int((time.perf_counter() - t0) * 1000)
        changed = any(res.values())
        trace_box(
            "ENRICH MATCH",
            "SofaScore API (sofascore.com/api/v1) → Neon PostgreSQL",
            [label, f"Fetched data: {res}", f"Updated DB={changed} | Elapsed={ms}ms"],
            color="green" if changed else "yellow",
        )
        return changed
    except Exception as exc:
        ms = int((time.perf_counter() - t0) * 1000)
        trace_box(
            "ENRICH MATCH",
            "SofaScore API FAILED",
            [label, f"Error: {exc}", f"Elapsed={ms}ms"],
            color="red",
        )
        return False


def maybe_enrich_team(team: Team, current_player_count: int) -> bool:
    """Auto-fetch missing venue/coach/founded & squad for a team once (called asynchronously)."""
    t0 = time.perf_counter()
    label = f"Team #{team.pk} ({team.name_ar or team.name}) | sofascore_id={team.sofascore_id or 'NONE'} | players={current_player_count}"
    if not team_needs_enrich(team, current_player_count):
        trace_box("ENRICH TEAM", "SKIPPED (Already complete in DB)", [label], color="dim")
        return False
    if not cache.add(f"portal:on_demand:team:{team.pk}", 1, _LOCK_TTL):
        trace_box("ENRICH TEAM", "SKIPPED (5-min Cooldown Lock)", [label], color="yellow")
        return False

    need_detail = (
        team.venue_id is None
        or not (team.coach_name or "").strip()
        or team.founded is None
    )
    need_squad = current_player_count < 5
    changed = False
    created, updated = 0, 0
    try:
        provider = SofaScoreProvider(calm_mode=False)
        if need_detail:
            tid = int(team.sofascore_id)
            _upsert_team_full(provider, tid, {"id": tid, "name": team.name}, team.country or "", skip_detail=False)
            changed = True
        if need_squad:
            created, updated = _sync_team_squad_sofascore(provider, team)
            if created or updated:
                changed = True
        if team_needs_extras(team) and sync_team_extras_sofascore(provider, team):
            changed = True
        if changed:
            Team.objects.filter(pk=team.pk).update(last_synced_at=timezone.now())
        ms = int((time.perf_counter() - t0) * 1000)
        trace_box(
            "ENRICH TEAM",
            "SofaScore API (sofascore.com/api/v1) → Neon PostgreSQL",
            [label, f"need_detail={need_detail} | need_squad={need_squad} | players_created={created} updated={updated}", f"Elapsed={ms}ms"],
            color="green" if changed else "yellow",
        )
    except Exception as exc:
        trace_box("ENRICH TEAM", "SofaScore API FAILED", [label, f"Error: {exc}"], color="red")
    return changed
