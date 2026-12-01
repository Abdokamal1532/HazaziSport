"""Read-only selectors for match lists and live match counts."""

from datetime import timedelta
from typing import Any

from django.db.models import Q, QuerySet
from django.utils import timezone

from apps.matches.models import Match


def count_live_matches() -> int:
    return Match.objects.filter(
        status__in=[Match.StatusChoices.LIVE, Match.StatusChoices.HALFTIME]
    ).count()


_MATCH_LIST_ONLY = (
    "id", "kickoff_at", "status", "minute", "clock_display",
    "home_score", "away_score", "source", "is_manual", "is_hidden", "is_featured",
    "league__id", "league__name", "league__name_ar",
    "home_team__id", "home_team__name", "home_team__name_ar", "home_team__short_name", "home_team__colors",
    "away_team__id", "away_team__name", "away_team__name_ar", "away_team__short_name", "away_team__colors",
    "venue__id", "venue__name",
)


def get_live_matches(limit: int = 30) -> QuerySet[Match]:
    return (
        Match.objects.filter(status__in=[Match.StatusChoices.LIVE, Match.StatusChoices.HALFTIME])
        .select_related("league", "home_team", "away_team")
        .only(*_MATCH_LIST_ONLY[:-2])
        .order_by("kickoff_at")[:limit]
    )


def filter_matches(params: dict[str, Any]) -> QuerySet[Match]:
    """Return a lightweight QuerySet fetching ONLY visible match text columns."""
    qs = Match.objects.select_related("league", "home_team", "away_team", "venue").only(*_MATCH_LIST_ONLY)
    q = (params.get("q") or "").strip()
    date_preset = (params.get("date") or "").strip()
    date_from = (params.get("date_from") or "").strip()
    date_to = (params.get("date_to") or "").strip()
    league_id = (params.get("league") or "").strip()
    team_id = (params.get("team") or "").strip()
    status = (params.get("status") or "").strip()
    source = (params.get("source") or "").strip()
    category = (params.get("category") or "").strip()
    region = (params.get("region") or "").strip()

    today = timezone.now().date()
    if date_preset == "today":
        qs = qs.filter(kickoff_at__date=today)
    elif date_preset == "yesterday":
        qs = qs.filter(kickoff_at__date=today - timedelta(days=1))
    elif date_preset == "tomorrow":
        qs = qs.filter(kickoff_at__date=today + timedelta(days=1))
    if date_from:
        qs = qs.filter(kickoff_at__date__gte=date_from)
    if date_to:
        qs = qs.filter(kickoff_at__date__lte=date_to)
    if league_id.isdigit():
        qs = qs.filter(league_id=int(league_id))
    if team_id.isdigit():
        tid = int(team_id)
        qs = qs.filter(Q(home_team_id=tid) | Q(away_team_id=tid))
    if status:
        qs = qs.filter(status=status)
    if source:
        qs = qs.filter(source=source)
    if category:
        qs = qs.filter(league__category=category)
    if region:
        qs = qs.filter(league__country_name__iexact=region)
    if q:
        qs = qs.filter(
            Q(home_team__name__icontains=q)
            | Q(home_team__name_ar__icontains=q)
            | Q(away_team__name__icontains=q)
            | Q(away_team__name_ar__icontains=q)
            | Q(league__name__icontains=q)
            | Q(league__name_ar__icontains=q)
        )
    return qs.order_by("-kickoff_at")
