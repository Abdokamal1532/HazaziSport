"""Read-only selectors for match details (header, lineups, changes, events)."""

from django.db.models import Prefetch, QuerySet

from apps.matches.models import Lineup, LineupChange, LineupPlayer, Match, MatchEvent


def get_match_header(match_id: int) -> Match:
    return Match.objects.select_related("league", "season", "home_team", "away_team", "venue").get(
        pk=match_id
    )


def get_lineups(match: Match) -> dict[str, Lineup | None]:
    players_qs = LineupPlayer.objects.select_related("player").order_by("role", "grid_row", "grid_col")
    lineups = list(
        Lineup.objects.filter(match=match)
        .select_related("team")
        .prefetch_related(Prefetch("players", queryset=players_qs))
    )
    by_team = {lu.team_id: lu for lu in lineups}
    return {
        "home": by_team.get(match.home_team_id),
        "away": by_team.get(match.away_team_id),
    }


def get_lineup_changes(match: Match) -> QuerySet[LineupChange]:
    return LineupChange.objects.filter(match=match).select_related("team").order_by("minute", "detected_at")


def get_events(match: Match) -> QuerySet[MatchEvent]:
    return (
        MatchEvent.objects.filter(match=match)
        .select_related("team", "player", "related_player")
        .order_by("minute", "extra_minute", "id")
    )
