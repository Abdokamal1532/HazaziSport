"""Cached loaders for Phase 8 Team Detail & Phase 9 Player Detail pages."""

from typing import Any

from django.core.cache import cache
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone

from apps.editorial.models import Article
from apps.leagues.models import League, Standing
from apps.matches.models import LineupPlayer, Match, MatchEvent
from apps.players.models import Player
from apps.portal.on_demand import team_needs_enrich
from apps.teams.models import Team

_POS_GROUPS = [
    ("GK", "🧤 حراس المرمى", ("gk", "goalkeeper", "حارس")),
    ("DF", "🛡️ خط الدفاع", ("df", "def", "defender", "cb", "lb", "rb", "دفاع")),
    ("MF", "⚙️ خط الوسط", ("mf", "mid", "midfielder", "cm", "dm", "am", "وسط")),
    ("FW", "⚡ خط الهجوم", ("fw", "fwd", "att", "forward", "st", "cf", "lw", "rw", "هجوم")),
]


def _classify_pos(pos: str) -> str:
    low = (pos or "").strip().lower()
    for code, _, keys in _POS_GROUPS:
        if any(k in low for k in keys):
            return code
    return "OTHER"


def get_team_detail_data(team_id: int) -> dict[str, Any]:
    """Load Team profile: Venue, Form, Fixtures, Results, Grouped Squad, Standings & News."""
    cache_key = f"portal:team_v2:{team_id}"
    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    team = get_object_or_404(
        Team.objects.select_related("venue").defer("raw_api_data", "venue__raw_api_data"),
        pk=team_id,
    )

    base_mq = (
        Match.objects.filter(Q(home_team_id=team.pk) | Q(away_team_id=team.pk), is_hidden=False)
        .select_related("league", "home_team", "away_team")
        .only(
            "id", "status", "kickoff_at", "minute", "clock_display",
            "home_score", "away_score", "has_lineups",
            "league__id", "league__name", "league__name_ar", "league__slug", "league__logo_url",
            "home_team__id", "home_team__name", "home_team__name_ar", "home_team__logo_url",
            "away_team__id", "away_team__name", "away_team__name_ar", "away_team__logo_url",
        )
    )
    upcoming = list(
        base_mq.filter(status__in=[Match.StatusChoices.LIVE, Match.StatusChoices.HALFTIME, Match.StatusChoices.SCHEDULED])
        .order_by("kickoff_at")[:15]
    )
    recent = list(base_mq.filter(status=Match.StatusChoices.FINISHED).order_by("-kickoff_at")[:15])

    form_badges: list[str] = []
    for m in recent[:5]:
        hs, aws = m.home_score or 0, m.away_score or 0
        if hs == aws:
            form_badges.append("D")
        elif (m.home_team_id == team.pk and hs > aws) or (m.away_team_id == team.pk and aws > hs):
            form_badges.append("W")
        else:
            form_badges.append("L")

    players = list(
        Player.objects.filter(team_id=team.pk)
        .only("id", "name", "name_ar", "position", "position_detail", "shirt_number", "nationality", "thumb")
        .order_by("shirt_number", "name")[:60]
    )
    grouped: dict[str, list[Player]] = {}
    for p in players:
        grouped.setdefault(_classify_pos(p.position), []).append(p)
    squad_groups = [
        {"label": lbl, "players": grouped[code]} for code, lbl, _ in _POS_GROUPS if grouped.get(code)
    ]
    if grouped.get("OTHER"):
        squad_groups.append({"label": "🏃 لاعبون آخرون", "players": grouped["OTHER"]})

    standings = list(
        Standing.objects.filter(team_id=team.pk)
        .select_related("season__league")
        .only(
            "id", "rank", "played", "won", "drawn", "lost", "goal_diff", "points",
            "season__label", "season__league__name", "season__league__name_ar",
            "season__league__slug", "season__league__logo_url",
        )
        .order_by("-season__is_current", "rank")[:10]
    )

    now = timezone.now()
    team_news = list(
        Article.objects.filter(status=Article.StatusChoices.PUBLISHED)
        .filter(Q(team_id=team.pk) | Q(teams__id=team.pk))
        .filter(Q(published_at__isnull=True) | Q(published_at__lte=now))
        .select_related("cover_media")
        .only("id", "title", "slug", "excerpt", "category", "reading_time_minutes", "views_count", "cover_image", "cover_image_url", "cover_media__file")
        .distinct()
        .order_by("-published_at", "-created_at")[:6]
    )

    raw_t = team.raw_api_data if isinstance(team.raw_api_data, dict) else {}
    club_extras = raw_t.get("club_extras") if isinstance(raw_t.get("club_extras"), dict) else {}

    data = {
        "team": team,
        "upcoming_matches": upcoming,
        "recent_results": recent,
        "form_badges": form_badges,
        "squad_groups": squad_groups,
        "players_total": len(players),
        "standings": standings,
        "team_news": team_news,
        "transfers_in": club_extras.get("transfers_in") or [],
        "transfers_out": club_extras.get("transfers_out") or [],
        "club_tournaments": club_extras.get("tournaments") or [],
        "needs_enrich": team_needs_enrich(team, len(players)),
    }
    cache.set(cache_key, data, 60)
    return data


def get_player_detail_data(player_id: int) -> dict[str, Any]:
    """Load Player profile: bio/physical stats, lineup ratings, match events, rich SofaScore data & news."""
    from apps.portal.player_enrich import build_player_rich_context

    cache_key = f"portal:player_v2:{player_id}"
    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    player = get_object_or_404(Player.objects.select_related("team"), pk=player_id)

    appearances = list(
        LineupPlayer.objects.filter(player_id=player.pk)
        .select_related("lineup__match__league", "lineup__match__home_team", "lineup__match__away_team")
        .order_by("-lineup__match__kickoff_at")[:15]
    )
    rich = build_player_rich_context(player)
    log_ratings = [m["rating"] for m in rich["match_log"] if m.get("rating")]
    ratings = [a.rating for a in appearances if a.rating] or log_ratings
    avg_rating = round(sum(ratings) / len(ratings), 2) if ratings else None

    ev_qs = MatchEvent.objects.filter(player_id=player.pk)
    goals = ev_qs.filter(type__in=[MatchEvent.EventType.GOAL, MatchEvent.EventType.PENALTY]).count() or sum(m.get("goals", 0) for m in rich["match_log"])
    yellows = ev_qs.filter(type=MatchEvent.EventType.YELLOW).count() or sum(m.get("yellows", 0) for m in rich["match_log"])
    reds = ev_qs.filter(type=MatchEvent.EventType.RED).count() or sum(m.get("reds", 0) for m in rich["match_log"])
    assists = MatchEvent.objects.filter(
        related_player_id=player.pk, type__in=[MatchEvent.EventType.GOAL, MatchEvent.EventType.PENALTY]
    ).count()

    now = timezone.now()
    player_news = list(
        Article.objects.filter(status=Article.StatusChoices.PUBLISHED)
        .filter(Q(player_id=player.pk) | Q(players__id=player.pk))
        .filter(Q(published_at__isnull=True) | Q(published_at__lte=now))
        .select_related("cover_media")
        .only("id", "title", "slug", "excerpt", "category", "reading_time_minutes", "views_count", "cover_image", "cover_image_url", "cover_media__file")
        .distinct()
        .order_by("-published_at", "-created_at")[:6]
    )

    data = {
        "player": player,
        "appearances": appearances,
        "avg_rating": avg_rating,
        "stats_summary": {
            "apps": max(len(appearances), rich["match_log_summary"]["starters"] + rich["match_log_summary"]["subs"]),
            "goals": goals, "assists": assists, "yellows": yellows, "reds": reds,
        },
        "player_news": player_news,
        **rich,
    }
    cache.set(cache_key, data, 30)
    return data


def get_search_results(q: str) -> dict[str, Any]:
    """Unified 5-section search capped at 10 items per section for Neon speed."""
    term = (q or "").strip()
    if not term:
        return {"q": "", "leagues": [], "teams": [], "players": [], "matches": [], "articles": [], "total": 0}

    leagues = list(
        League.objects.filter(Q(name__icontains=term) | Q(name_ar__icontains=term) | Q(country__icontains=term))
        .only("id", "name", "name_ar", "slug", "country", "category", "logo_url")
        .order_by("name")[:10]
    )
    teams = list(
        Team.objects.filter(Q(name__icontains=term) | Q(name_ar__icontains=term) | Q(country__icontains=term))
        .only("id", "name", "name_ar", "country", "logo_url")
        .order_by("name")[:10]
    )
    players = list(
        Player.objects.filter(Q(name__icontains=term) | Q(name_ar__icontains=term))
        .select_related("team")
        .only("id", "name", "name_ar", "position", "shirt_number", "team__id", "team__name", "team__name_ar")
        .order_by("name")[:10]
    )
    matches = list(
        Match.objects.filter(
            Q(home_team__name__icontains=term)
            | Q(home_team__name_ar__icontains=term)
            | Q(away_team__name__icontains=term)
            | Q(away_team__name_ar__icontains=term)
            | Q(league__name__icontains=term)
            | Q(league__name_ar__icontains=term),
            is_hidden=False,
        )
        .select_related("home_team", "away_team", "league")
        .only(
            "id", "status", "kickoff_at", "home_score", "away_score",
            "home_team__name", "home_team__name_ar", "away_team__name", "away_team__name_ar",
            "league__name", "league__name_ar",
        )
        .order_by("-kickoff_at")[:10]
    )
    now = timezone.now()
    articles = list(
        Article.objects.filter(status=Article.StatusChoices.PUBLISHED)
        .filter(Q(published_at__isnull=True) | Q(published_at__lte=now))
        .filter(Q(title__icontains=term) | Q(subtitle__icontains=term) | Q(tags__icontains=term))
        .only("id", "title", "slug", "category", "reading_time_minutes", "views_count")
        .order_by("-published_at")[:10]
    )
    total = len(leagues) + len(teams) + len(players) + len(matches) + len(articles)
    return {
        "q": term,
        "leagues": leagues,
        "teams": teams,
        "players": players,
        "matches": matches,
        "articles": articles,
        "total": total,
    }
