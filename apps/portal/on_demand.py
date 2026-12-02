"""On-Demand Auto-Enrich: fetch missing match/team data once on visitor open & persist to Neon."""

from contextlib import suppress
from datetime import timedelta

from django.core.cache import cache
from django.utils import timezone

from apps.matches.models import Match
from apps.sync.providers.sofascore import SofaScoreProvider
from apps.sync.services.sofascore_apply import sync_match_from_sofascore
from apps.sync.tasks.sofascore_bootstrap import (
    _sync_team_squad_sofascore,
    _upsert_team_full,
)
from apps.teams.models import Team

_LOCK_TTL = 300  # 5 minutes per entity so concurrent visitors never duplicate requests


def maybe_enrich_match(match: Match) -> bool:
    """Auto-fetch missing lineups, stats & events for a match once when opened by a visitor."""
    if not match.sofascore_id:
        return False

    now = timezone.now()
    if match.status in (Match.StatusChoices.POSTPONED, Match.StatusChoices.CANCELLED):
        return False
    if match.status == Match.StatusChoices.SCHEDULED:
        if not match.kickoff_at or match.kickoff_at > now + timedelta(minutes=60):
            return False
        if match.has_lineups:
            return False
    elif match.has_lineups and bool(match.stats):
        return False

    if not cache.add(f"portal:on_demand:match:{match.pk}", 1, _LOCK_TTL):
        return False

    with suppress(Exception):
        res = sync_match_from_sofascore(match, include_lineups=True)
        return any(res.values())
    return False


def maybe_enrich_team(team: Team, current_player_count: int) -> bool:
    """Auto-fetch missing venue/coach/founded & squad for a team once when opened by a visitor."""
    if not team.sofascore_id or not str(team.sofascore_id).isdigit():
        return False

    need_detail = (
        team.venue_id is None
        or not (team.coach_name or "").strip()
        or team.founded is None
    )
    need_squad = current_player_count < 5
    if not need_detail and not need_squad:
        return False

    if not cache.add(f"portal:on_demand:team:{team.pk}", 1, _LOCK_TTL):
        return False

    changed = False
    with suppress(Exception):
        provider = SofaScoreProvider(calm_mode=False)
        if need_detail:
            tid = int(team.sofascore_id)
            _upsert_team_full(
                provider,
                tid,
                {"id": tid, "name": team.name},
                team.country or "",
                skip_detail=False,
            )
            changed = True
        if need_squad:
            created, updated = _sync_team_squad_sofascore(provider, team)
            if created or updated:
                changed = True
        if changed:
            Team.objects.filter(pk=team.pk).update(last_synced_at=timezone.now())
    return changed
