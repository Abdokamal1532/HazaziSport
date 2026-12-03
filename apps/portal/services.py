"""Cached data loaders for the public Hazazi Sport portal (fast on Neon)."""

from collections import OrderedDict
from datetime import date, datetime, timedelta
from typing import Any

from django.core.cache import cache
from django.db.models import Q
from django.utils import timezone

from apps.editorial.models import Article
from apps.leagues.models import Standing
from apps.matches.models import Match
from apps.portal.news_service import live_articles_q

_MAJOR_KEYWORDS = (
    "champions league", "premier league", "la liga", "laliga", "serie a", "bundesliga",
    "ligue 1", "saudi", "roshn", "egypt", "europa", "world cup", "afcon", "euro ",
    "أبطال", "الإنجليزي", "الإسباني", "الإيطالي", "الألماني", "الفرنسي", "روشن", "السعودي", "المصري", "كأس العالم",
)
_CAT_ORDER = {"continental": 1, "first_tier": 2, "national": 2, "cup": 3, "second_tier": 4, "women": 5, "youth": 6}


def _group_matches_by_league(matches: list[Match]) -> list[dict[str, Any]]:
    grouped: OrderedDict[int, dict[str, Any]] = OrderedDict()
    for m in matches:
        lg = m.league
        if lg.pk not in grouped:
            grouped[lg.pk] = {
                "league_id": lg.pk,
                "league_name": lg.name_ar or lg.name,
                "league_slug": lg.slug,
                "league_logo": lg.logo_url,
                "country": lg.country,
                "category": lg.category,
                "has_live": False,
                "matches": [],
            }
        if m.is_live_now:
            grouped[lg.pk]["has_live"] = True
        grouped[lg.pk]["matches"].append(m)

    def _sort_key(g: dict[str, Any]) -> tuple[int, int, int, str]:
        name_low = g["league_name"].lower()
        is_major = 0 if any(k in name_low for k in _MAJOR_KEYWORDS) else 1
        return (0 if g["has_live"] else 1, is_major, _CAT_ORDER.get(g["category"], 5), g["league_name"])

    return sorted(grouped.values(), key=_sort_key)


def _fetch_matches_window(start_dt, end_dt, limit: int = 40) -> list[Match]:
    return list(
        Match.objects.filter(is_hidden=False, kickoff_at__gte=start_dt, kickoff_at__lt=end_dt)
        .select_related("league", "home_team", "away_team")
        .only(
            "id", "status", "kickoff_at", "minute", "clock_display",
            "home_score", "away_score", "has_lineups",
            "league__id", "league__name", "league__name_ar", "league__slug", "league__country", "league__category", "league__logo_url",
            "home_team__id", "home_team__name", "home_team__name_ar", "home_team__logo_url",
            "away_team__id", "away_team__name", "away_team__name_ar", "away_team__logo_url",
        )
        .order_by("league__name", "kickoff_at")[:limit]
    )


def get_homepage_data() -> dict[str, Any]:
    """Load all Homepage sections in one 20-second cached bundle."""
    cached = cache.get("portal:home_data_v1")
    if cached is not None:
        return cached

    now = timezone.now()
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    tomorrow_start = today_start + timedelta(days=1)
    day_after_start = today_start + timedelta(days=2)
    yesterday_start = today_start - timedelta(days=1)

    live_matches = list(
        Match.objects.filter(
            is_hidden=False,
            status__in=[Match.StatusChoices.LIVE, Match.StatusChoices.HALFTIME],
        )
        .select_related("league", "home_team", "away_team")
        .only(
            "id", "status", "kickoff_at", "minute", "clock_display",
            "home_score", "away_score", "has_lineups",
            "league__id", "league__name", "league__name_ar", "league__slug", "league__country", "league__category", "league__logo_url",
            "home_team__id", "home_team__name", "home_team__name_ar", "home_team__logo_url",
            "away_team__id", "away_team__name", "away_team__name_ar", "away_team__logo_url",
        )
        .order_by("league__name", "kickoff_at")[:40]
    )
    today_matches = _fetch_matches_window(today_start, tomorrow_start, limit=45)
    tomorrow_matches = _fetch_matches_window(tomorrow_start, day_after_start, limit=35)
    yesterday_matches = _fetch_matches_window(yesterday_start, today_start, limit=35)

    articles = list(
        Article.objects.filter(live_articles_q(now))
        .filter(Q(homepage_until__isnull=True) | Q(homepage_until__gte=now))
        .filter(Q(expires_at__isnull=True) | Q(expires_at__gte=now))
        .select_related("league", "cover_media")
        .only(
            "id", "title", "subtitle", "slug", "excerpt", "category",
            "published_at", "is_breaking", "is_pinned", "pin_order",
            "views_count", "reading_time_minutes", "cover_image", "cover_image_url",
            "cover_media__id", "cover_media__file",
            "league__id", "league__name", "league__name_ar",
        )
        .order_by("-is_pinned", "pin_order", "-published_at", "-created_at")[:13]
    )

    # Quick standings widget: pick the first league that has standing rows
    standings_rows: list[Standing] = []
    standings_league_name = ""
    sample_row = (
        Standing.objects.select_related("season__league")
        .only("id", "season_id", "season__league__name", "season__league__name_ar")
        .order_by("-season__is_current", "-season__label", "rank")
        .first()
    )
    if sample_row:
        standings_league_name = sample_row.season.league.name_ar or sample_row.season.league.name
        standings_rows = list(
            Standing.objects.filter(season_id=sample_row.season_id)
            .select_related("team")
            .only(
                "id", "rank", "played", "won", "drawn", "lost", "goal_diff", "points", "form",
                "team__id", "team__name", "team__name_ar",
            )
            .order_by("rank")[:8]
        )

    breaking_cards = [a for a in articles if a.is_breaking or a.is_pinned][:10] or articles[:10]

    data = {
        "live_groups": _group_matches_by_league(live_matches),
        "live_total": len(live_matches),
        "today_groups": _group_matches_by_league(today_matches),
        "today_total": len(today_matches),
        "tomorrow_groups": _group_matches_by_league(tomorrow_matches),
        "tomorrow_total": len(tomorrow_matches),
        "yesterday_groups": _group_matches_by_league(yesterday_matches),
        "yesterday_total": len(yesterday_matches),
        "breaking_cards": breaking_cards,
        "hero_article": articles[0] if articles else None,
        "side_articles": articles[1:4],
        "latest_articles": articles[4:13] if len(articles) > 4 else articles,
        "standings_league_name": standings_league_name,
        "standings_rows": standings_rows,
    }
    cache.set("portal:home_data_v1", data, 20)
    return data


def get_matches_page_data(
    *,
    date_str: str = "",
    status: str = "all",
    category: str = "",
    q: str = "",
) -> dict[str, Any]:
    """Load filtered Matches Center data (date strip + status + 7 categories + search)."""
    now = timezone.now()
    today = now.date()
    selected_date = today
    if date_str:
        try:
            selected_date = date.fromisoformat(date_str)
        except ValueError:
            selected_date = today

    cache_key = f"portal:matches_v1:{selected_date.isoformat()}:{status}:{category}"
    if not q:
        cached = cache.get(cache_key)
        if cached is not None:
            return cached

    qs = (
        Match.objects.filter(is_hidden=False)
        .select_related("league", "home_team", "away_team")
        .only(
            "id", "status", "kickoff_at", "minute", "clock_display",
            "home_score", "away_score", "has_lineups",
            "league__id", "league__name", "league__name_ar", "league__slug", "league__country", "league__category", "league__logo_url",
            "home_team__id", "home_team__name", "home_team__name_ar", "home_team__logo_url",
            "away_team__id", "away_team__name", "away_team__name_ar", "away_team__logo_url",
        )
    )

    if status == "live":
        qs = qs.filter(status__in=[Match.StatusChoices.LIVE, Match.StatusChoices.HALFTIME])
    else:
        tz = timezone.get_current_timezone()
        day_start = timezone.make_aware(datetime.combine(selected_date, datetime.min.time()), tz)
        day_end = day_start + timedelta(days=1)
        qs = qs.filter(kickoff_at__gte=day_start, kickoff_at__lt=day_end)
        if status == "scheduled":
            qs = qs.filter(status=Match.StatusChoices.SCHEDULED)
        elif status == "finished":
            qs = qs.filter(status=Match.StatusChoices.FINISHED)

    if category:
        qs = qs.filter(league__category=category)
    if q:
        qs = qs.filter(
            Q(home_team__name__icontains=q)
            | Q(home_team__name_ar__icontains=q)
            | Q(away_team__name__icontains=q)
            | Q(away_team__name_ar__icontains=q)
            | Q(league__name__icontains=q)
            | Q(league__name_ar__icontains=q)
        )

    matches = list(qs.order_by("league__name", "kickoff_at")[:120])
    date_strip = []
    for offset in (-2, -1, 0, 1, 2):
        d = today + timedelta(days=offset)
        lbl = {(-1): "أمس", 0: "اليوم", 1: "غداً"}.get(offset, d.strftime("%d/%m"))
        date_strip.append({"iso": d.isoformat(), "label": lbl, "sub": d.strftime("%d/%m"), "active": d == selected_date and status != "live"})

    result = {
        "match_groups": _group_matches_by_league(matches),
        "matches_total": len(matches),
        "selected_date": selected_date.isoformat(),
        "date_strip": date_strip,
        "active_status": status,
        "active_category": category,
        "search_q": q,
    }
    if not q:
        cache.set(cache_key, result, 20)
    return result
