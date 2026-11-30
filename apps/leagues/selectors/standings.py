"""Read-only selectors for leagues, seasons, and standings."""

from django.db.models import Count, Prefetch, QuerySet

from apps.leagues.models import League, Season, Standing


def get_leagues_overview() -> QuerySet[League]:
    """Return leagues annotated with current seasons and team counts."""
    current_seasons = Prefetch(
        "seasons",
        queryset=Season.objects.filter(is_current=True).annotate(teams_count=Count("standings")),
        to_attr="current_seasons",
    )
    return League.objects.prefetch_related(current_seasons)


def get_current_season(league: League) -> Season | None:
    return league.seasons.filter(is_current=True).first() or league.seasons.first()


def get_season_standings(season: Season | None) -> QuerySet[Standing]:
    if not season:
        return Standing.objects.none()
    return Standing.objects.filter(season=season).select_related("team").order_by("rank", "-points", "-goal_diff")
