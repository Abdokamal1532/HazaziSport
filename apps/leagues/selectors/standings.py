"""Read-only selectors for leagues, seasons, and standings (strict .only() for minimal Neon payload)."""

from django.db.models import Prefetch, QuerySet

from apps.leagues.models import League, Season, Standing


def get_leagues_overview() -> QuerySet[League]:
    """Return ONLY visible league text fields + current season label (zero JSON/blobs)."""
    current_seasons = Prefetch(
        "seasons",
        queryset=Season.objects.filter(is_current=True).only("id", "league_id", "label", "is_current"),
        to_attr="current_seasons",
    )
    return League.objects.only(
        "id", "name", "name_ar", "country", "country_name", "category", "is_active", "is_featured"
    ).prefetch_related(current_seasons)


def get_current_season(league: League) -> Season | None:
    return (
        league.seasons.only("id", "league_id", "label", "is_current").filter(is_current=True).first()
        or league.seasons.only("id", "league_id", "label", "is_current").first()
    )


def get_season_standings(season: Season | None) -> QuerySet[Standing]:
    if not season:
        return Standing.objects.none()
    return (
        Standing.objects.filter(season=season)
        .select_related("team")
        .only(
            "id", "season_id", "rank", "played", "won", "drawn", "lost",
            "goals_for", "goals_against", "goal_diff", "points",
            "form", "zone", "is_manual", "manual_edit_reason",
            "team__id", "team__name", "team__name_ar", "team__short_name", "team__colors",
        )
        .order_by("rank", "-points", "-goal_diff")
    )
