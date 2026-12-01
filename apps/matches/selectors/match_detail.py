"""Read-only selectors for match details (header, lineups, changes, events) optimized for Neon."""

from django.db.models import Prefetch, QuerySet

from apps.matches.models import Lineup, LineupChange, LineupPlayer, Match, MatchEvent


def get_match_header(match_id: int) -> Match:
    return (
        Match.objects.select_related("league", "season", "home_team", "away_team", "venue")
        .defer(
            "player_heatmaps",
            "league__raw_api_data",
            "home_team__raw_api_data",
            "away_team__raw_api_data",
            "venue__raw_api_data",
        )
        .get(pk=match_id)
    )


def get_lineups(match: Match) -> dict[str, Lineup | None]:
    players_qs = (
        LineupPlayer.objects.select_related("player")
        .only(
            "id", "lineup_id", "role", "shirt_number", "position",
            "grid_row", "grid_col", "rating", "subbed_in_minute", "subbed_out_minute",
            "player__id", "player__name", "player__name_ar", "player__photo", "player__cutout_url", "player__thumb",
        )
        .order_by("role", "grid_row", "grid_col")
    )
    lineups = list(
        Lineup.objects.filter(match=match)
        .select_related("team")
        .only("id", "match_id", "team_id", "formation", "coach_name", "team__id", "team__name", "team__name_ar")
        .prefetch_related(Prefetch("players", queryset=players_qs))
    )
    by_team = {lu.team_id: lu for lu in lineups}
    return {
        "home": by_team.get(match.home_team_id),
        "away": by_team.get(match.away_team_id),
    }


def get_lineup_changes(match: Match) -> QuerySet[LineupChange]:
    return (
        LineupChange.objects.filter(match=match)
        .select_related("team")
        .only("id", "match_id", "team_id", "field", "minute", "old_value", "new_value", "detected_at", "team__id", "team__name", "team__name_ar")
        .order_by("minute", "detected_at")
    )


def get_events(match: Match) -> QuerySet[MatchEvent]:
    return (
        MatchEvent.objects.filter(match=match)
        .select_related("team", "player", "related_player")
        .only(
            "id", "match_id", "team_id", "minute", "extra_minute", "type", "detail",
            "team__id", "team__name", "team__name_ar",
            "player__id", "player__name", "player__name_ar",
            "related_player__id", "related_player__name", "related_player__name_ar",
        )
        .order_by("minute", "extra_minute", "id")
    )
