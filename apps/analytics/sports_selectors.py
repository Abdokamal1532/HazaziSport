"""Exclusive Hazazi Sport Content Intelligence Selector: Top Matches, Articles, Leagues, Teams, Funnel & Ads."""

from __future__ import annotations

from typing import Any

from django.db.models import Avg, Count
from django.utils import timezone

from apps.analytics.models import PageVisit, VisitorSession
from apps.analytics.selectors import parse_period
from apps.analytics.services.google_auth import format_duration
from apps.editorial.models import AdCampaign, Article
from apps.leagues.models import League
from apps.matches.models import Match
from apps.players.models import Player
from apps.teams.models import Team


def get_sports_intelligence_payload(
    period: str = "30d",
    start_str: str | None = None,
    end_str: str | None = None,
) -> dict[str, Any]:
    """Return top visited matches, articles, teams, leagues, reader funnel & catalog counts."""
    p_key, start_dt, end_dt, _, _ = parse_period(period, start_str, end_str)
    pv = PageVisit.objects.filter(timestamp__range=(start_dt, end_dt)).exclude(
        session__device_type=VisitorSession.DeviceType.BOT
    )

    type_labels = dict(PageVisit.PageType.choices)
    by_type = [
        {"type": r["page_type"], "label": type_labels.get(r["page_type"], r["page_type"]), "views": r["c"]}
        for r in pv.values("page_type").annotate(c=Count("id")).order_by("-c")
    ]
    type_map = {x["type"]: x["views"] for x in by_type}

    m_hits = list(
        pv.filter(page_type=PageVisit.PageType.MATCH_DETAIL)
        .exclude(content_slug="")
        .values("content_slug")
        .annotate(views=Count("id"), avg_time=Avg("time_on_page_seconds"))
        .order_by("-views")[:12]
    )
    m_ids = [int(x["content_slug"]) for x in m_hits if x["content_slug"].isdigit()]
    m_map = {
        m.pk: m
        for m in Match.objects.filter(pk__in=m_ids).select_related("home_team", "away_team", "league").only(
            "id", "home_score", "away_score", "status", "home_team__name", "home_team__name_ar",
            "away_team__name", "away_team__name_ar", "league__name", "league__name_ar",
        )
    }
    top_matches = []
    for h in m_hits:
        mid = int(h["content_slug"]) if h["content_slug"].isdigit() else 0
        m = m_map.get(mid)
        if m:
            top_matches.append({
                "id": m.pk,
                "title": f"{m.home_team.name_ar or m.home_team.name} × {m.away_team.name_ar or m.away_team.name}",
                "league": m.league.name_ar or m.league.name,
                "score": f"{m.home_score} - {m.away_score}" if m.home_score is not None else "قادمة",
                "views": h["views"],
                "avg_time": format_duration(h["avg_time"] or 0),
            })

    top_articles = [
        {
            "id": a.pk,
            "title": a.title[:75],
            "slug": a.slug,
            "category": a.get_category_display(),
            "views": a.views_count,
            "reading_min": a.reading_time_minutes,
        }
        for a in Article.objects.filter(status=Article.StatusChoices.PUBLISHED)
        .only("id", "title", "slug", "category", "views_count", "reading_time_minutes")
        .order_by("-views_count")[:10]
    ]

    t_hits = list(
        pv.filter(page_type=PageVisit.PageType.TEAM_DETAIL)
        .exclude(content_slug="")
        .values("content_slug")
        .annotate(views=Count("id"))
        .order_by("-views")[:10]
    )
    t_ids = [int(x["content_slug"]) for x in t_hits if x["content_slug"].isdigit()]
    t_map = {t.pk: (t.name_ar or t.name) for t in Team.objects.filter(pk__in=t_ids).only("id", "name", "name_ar")}
    top_teams = [
        {"id": int(x["content_slug"]), "name": t_map.get(int(x["content_slug"]), f"Team #{x['content_slug']}"), "views": x["views"]}
        for x in t_hits if x["content_slug"].isdigit()
    ]

    l_hits = list(
        pv.filter(page_type=PageVisit.PageType.LEAGUE_DETAIL)
        .exclude(content_slug="")
        .values("content_slug")
        .annotate(views=Count("id"))
        .order_by("-views")[:10]
    )
    l_map = {
        lg.slug: (lg.name_ar or lg.name)
        for lg in League.objects.filter(slug__in=[x["content_slug"] for x in l_hits]).only("slug", "name", "name_ar")
    }
    top_leagues = [{"slug": x["content_slug"], "name": l_map.get(x["content_slug"], x["content_slug"]), "views": x["views"]} for x in l_hits]

    funnel = [
        {"stage": "1. الرئيسية", "count": type_map.get(PageVisit.PageType.HOME, 0)},
        {"stage": "2. مركز المباريات والأخبار", "count": type_map.get(PageVisit.PageType.MATCHES, 0) + type_map.get(PageVisit.PageType.NEWS_LIST, 0)},
        {"stage": "3. تفاصيل المباريات والمقالات", "count": type_map.get(PageVisit.PageType.MATCH_DETAIL, 0) + type_map.get(PageVisit.PageType.ARTICLE_DETAIL, 0)},
        {"stage": "4. الأندية واللاعبون والمفضلة", "count": type_map.get(PageVisit.PageType.TEAM_DETAIL, 0) + type_map.get(PageVisit.PageType.PLAYER_DETAIL, 0) + type_map.get(PageVisit.PageType.FAVORITES, 0)},
    ]

    catalog = {
        "leagues": League.objects.count(),
        "teams": Team.objects.count(),
        "players": Player.objects.count(),
        "matches": Match.objects.count(),
        "articles": Article.objects.filter(status=Article.StatusChoices.PUBLISHED).count(),
        "active_ads": AdCampaign.objects.filter(is_active=True).count(),
    }

    return {
        "period": p_key,
        "start_date": str(timezone.localtime(start_dt).date()),
        "end_date": str(timezone.localtime(end_dt).date()),
        "by_type": by_type,
        "top_matches": top_matches,
        "top_articles": top_articles,
        "top_teams": top_teams,
        "top_leagues": top_leagues,
        "funnel": funnel,
        "catalog": catalog,
    }
