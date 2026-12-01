"""Read-only selectors for teams."""

from typing import Any

from django.db.models import Q, QuerySet

from apps.teams.models import Team


def filter_teams(params: dict[str, Any]) -> QuerySet[Team]:
    """Return a lightweight QuerySet fetching ONLY visible team text columns."""
    qs = Team.objects.select_related("venue").only(
        "id", "name", "name_ar", "short_name", "country", "founded",
        "coach_name", "coach_name_ar", "colors", "source", "is_manual", "is_featured",
        "venue__id", "venue__name",
    )
    q = (params.get("q") or "").strip()
    country = (params.get("country") or "").strip()
    source = (params.get("source") or "").strip()

    if q:
        qs = qs.filter(
            Q(name__icontains=q)
            | Q(name_ar__icontains=q)
            | Q(short_name__icontains=q)
            | Q(coach_name__icontains=q)
        )
    if country:
        qs = qs.filter(country__iexact=country)
    if source:
        qs = qs.filter(source=source)
    return qs


def get_team_detail(team_id: int) -> Team:
    """Fetch a single team with its venue preloaded."""
    return Team.objects.select_related("venue").get(pk=team_id)


def get_distinct_countries() -> list[str]:
    return list(
        Team.objects.exclude(country="")
        .values_list("country", flat=True)
        .distinct()
        .order_by("country")
    )
