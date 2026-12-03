"""Cached loaders for Competitions Directory (7 categories), League Detail, Teams & Players."""

from typing import Any

from django.core.cache import cache
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone

from apps.editorial.models import Article
from apps.leagues.models import League, Season, Standing
from apps.leagues.selectors.standings import enrich_standings_with_form
from apps.matches.models import Match
from apps.portal.context_processors import COMPETITION_GROUPS_META


def get_competitions_page_data(*, category: str = "", q: str = "") -> dict[str, Any]:
    """Load the 7 Competition Categories directory with instant Arabic/English search."""
    valid_codes = {c for c, _, _ in COMPETITION_GROUPS_META}
    active_cat = category if category in valid_codes else ""
    cache_key = f"portal:competitions_v1:{active_cat}"
    if not q:
        cached = cache.get(cache_key)
        if cached is not None:
            return cached

    qs = League.objects.only("id", "name", "name_ar", "slug", "country", "category", "type", "logo_url")
    if active_cat:
        qs = qs.filter(category=active_cat)
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(name_ar__icontains=q) | Q(country__icontains=q))

    leagues = list(qs.order_by("country", "name")[:250])
    by_cat: dict[str, list[League]] = {}
    for lg in leagues:
        by_cat.setdefault(lg.category, []).append(lg)

    sections = []
    active_meta = None
    for code, icon, label in COMPETITION_GROUPS_META:
        if active_cat and code != active_cat:
            continue
        if code == active_cat:
            active_meta = {"code": code, "icon": icon, "label": label}
        items = by_cat.get(code, [])
        if items or active_cat:
            sections.append({"code": code, "icon": icon, "label": label, "leagues": items})

    data = {
        "sections": sections,
        "total_leagues": len(leagues),
        "active_category": active_cat,
        "active_meta": active_meta,
        "search_q": q,
    }
    if not q:
        cache.set(cache_key, data, 60)
    return data


def get_league_detail_data(slug: str, season_id: str = "") -> dict[str, Any]:
    """Load full League Detail page (Seasons, Standings, Fixtures, Results, Teams, News)."""
    cache_key = f"portal:league_v2:{slug}:{season_id}"
    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    league = get_object_or_404(League, slug=slug)
    seasons = list(Season.objects.filter(league_id=league.pk).order_by("-is_current", "-label")[:15])
    active_season = None
    if season_id.isdigit():
        active_season = next((s for s in seasons if s.pk == int(season_id)), None)
    if not active_season and seasons:
        active_season = seasons[0]

    standings: list[Standing] = []
    if active_season:
        standings = list(
            Standing.objects.filter(season_id=active_season.pk)
            .select_related("team")
            .only(
                "id", "rank", "played", "won", "drawn", "lost", "goals_for", "goals_against",
                "goal_diff", "points", "form", "zone",
                "team__id", "team__name", "team__name_ar", "team__short_name", "team__logo_url",
            )
            .order_by("rank", "-points")[:40]
        )
    standings_summary = enrich_standings_with_form(league, standings)

    base_mq = (
        Match.objects.filter(league_id=league.pk, is_hidden=False)
        .select_related("home_team", "away_team", "league")
        .only(
            "id", "status", "kickoff_at", "minute", "clock_display",
            "home_score", "away_score", "has_lineups",
            "league__id", "league__name", "league__name_ar", "league__slug", "league__logo_url",
            "home_team__id", "home_team__name", "home_team__name_ar", "home_team__logo_url",
            "away_team__id", "away_team__name", "away_team__name_ar", "away_team__logo_url",
        )
    )
    if active_season:
        base_mq = base_mq.filter(season_id=active_season.pk)

    upcoming_matches = list(
        base_mq.filter(status__in=[Match.StatusChoices.LIVE, Match.StatusChoices.HALFTIME, Match.StatusChoices.SCHEDULED])
        .order_by("kickoff_at")[:30]
    )
    recent_results = list(
        base_mq.filter(status=Match.StatusChoices.FINISHED).order_by("-kickoff_at")[:30]
    )

    teams_map: dict[int, Any] = {}
    for row in standings:
        teams_map[row.team_id] = row.team
    for m in upcoming_matches + recent_results:
        teams_map.setdefault(m.home_team_id, m.home_team)
        teams_map.setdefault(m.away_team_id, m.away_team)

    now = timezone.now()
    league_news = list(
        Article.objects.filter(status=Article.StatusChoices.PUBLISHED)
        .filter(Q(league_id=league.pk) | Q(leagues__id=league.pk))
        .filter(Q(published_at__isnull=True) | Q(published_at__lte=now))
        .select_related("cover_media")
        .only("id", "title", "slug", "excerpt", "category", "reading_time_minutes", "views_count", "cover_image", "cover_image_url", "cover_media__file")
        .distinct()
        .order_by("-published_at", "-created_at")[:9]
    )

    data = {
        "league": league,
        "seasons": seasons,
        "active_season": active_season,
        "standings": standings,
        "standings_summary": standings_summary,
        "upcoming_matches": upcoming_matches,
        "recent_results": recent_results,
        "teams": list(teams_map.values())[:40],
        "league_news": league_news,
    }
    cache.set(cache_key, data, 30)
    return data
