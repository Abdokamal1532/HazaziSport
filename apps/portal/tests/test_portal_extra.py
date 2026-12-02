"""Phase 9, 10 & 11 tests for Player Detail, Unified Search, Favorites, Static Pages, robots & sitemap."""

import pytest
from django.core.cache import cache
from django.urls import reverse
from django.utils import timezone

from apps.editorial.models import Article
from apps.leagues.models import League, Season
from apps.matches.models import Lineup, LineupPlayer, Match, MatchEvent
from apps.players.models import Player
from apps.teams.models import Team


@pytest.mark.django_db
def test_portal_player_detail_renders_ratings_goals_and_appearances(client) -> None:
    cache.clear()
    lg = League.objects.create(name="Premier League", name_ar="الدوري الإنجليزي", slug="epl-pl", category="first_tier")
    season = Season.objects.create(league=lg, label="2025-2026", is_current=True)
    t1 = Team.objects.create(name="Man City", name_ar="مانشستر سيتي", slug="mci-pl")
    t2 = Team.objects.create(name="Chelsea", name_ar="تشيلسي", slug="che-pl")
    p = Player.objects.create(name="Erling Haaland", name_ar="إيرلينج هالاند", team=t1, position="FW", shirt_number=9)
    m = Match.objects.create(
        league=lg, season=season, home_team=t1, away_team=t2,
        kickoff_at=timezone.now(), status=Match.StatusChoices.FINISHED, home_score=3, away_score=1,
    )
    lu = Lineup.objects.create(match=m, team=t1, formation="4-3-3")
    LineupPlayer.objects.create(lineup=lu, player=p, shirt_number=9, role="starter", rating=8.9)
    MatchEvent.objects.create(match=m, minute=22, type=MatchEvent.EventType.GOAL, team=t1, player=p)

    resp = client.get(reverse("portal:player_detail", args=[p.pk]))
    assert resp.status_code == 200
    html = resp.content.decode("utf-8")
    assert "إيرلينج هالاند" in html
    assert "مانشستر سيتي" in html
    assert "8.9" in html


@pytest.mark.django_db
def test_portal_unified_search_across_all_entities(client) -> None:
    cache.clear()
    Team.objects.create(name="Al Ittihad", name_ar="الاتحاد السعودي", slug="ittihad-sr", country="SA")
    Article.objects.create(title="انتصار كبير لنادي الاتحاد", body="تفاصيل", status=Article.StatusChoices.PUBLISHED)

    resp = client.get(reverse("portal:search") + "?q=الاتحاد")
    assert resp.status_code == 200
    html = resp.content.decode("utf-8")
    assert "الاتحاد السعودي" in html
    assert "انتصار كبير لنادي الاتحاد" in html


@pytest.mark.django_db
def test_portal_favorites_static_pages_robots_and_sitemap(client) -> None:
    cache.clear()
    for url_name in ("portal:favorites", "portal:about", "portal:privacy", "portal:terms", "portal:contact"):
        assert client.get(reverse(url_name)).status_code == 200

    robots = client.get(reverse("portal:robots_txt"))
    assert robots.status_code == 200 and "Sitemap:" in robots.content.decode("utf-8")

    sm = client.get(reverse("portal:sitemap_xml"))
    assert sm.status_code == 200 and "<urlset" in sm.content.decode("utf-8")

    t = Team.objects.create(name="Al Ahli", name_ar="الأهلي السعودي", slug="ahli-fav")
    fav_api = client.get(reverse("portal:api_favorites") + f"?teams={t.pk}")
    assert fav_api.status_code == 200
    assert fav_api.json()["teams"][0]["name"] == "الأهلي السعودي"


@pytest.mark.django_db
def test_arabic_article_slug_works_when_percent_encoded(client) -> None:
    """Vercel's WSGI bridge can leave Arabic slugs percent-encoded; ensure 200 OK."""
    from urllib.parse import quote

    from apps.portal.news_service import get_article_detail_data

    cache.clear()
    slug = "الأهلي-يتوصل-لاتفاق-مع-رضا-سليم"
    art = Article.objects.create(
        title="الأهلي يتوصل لاتفاق مع رضا سليم",
        slug=slug,
        body="تفاصيل الخبر",
        status=Article.StatusChoices.PUBLISHED,
    )
    encoded_once = quote(slug, safe="")
    encoded_twice = quote(encoded_once, safe="")

    assert get_article_detail_data(slug)["article"].pk == art.pk
    assert get_article_detail_data(encoded_once)["article"].pk == art.pk
    assert get_article_detail_data(encoded_twice)["article"].pk == art.pk
    assert client.get(f"/news/{encoded_once}/").status_code == 200
