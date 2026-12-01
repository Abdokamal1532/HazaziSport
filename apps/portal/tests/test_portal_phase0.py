"""Phase 0 & Phase 1 tests for the public user-facing Hazazi Sport portal."""

import pytest
from django.core.cache import cache
from django.urls import reverse
from django.utils import timezone

from apps.editorial.models import AdCampaign, AdGlobalSettings, Article
from apps.leagues.models import League, Season, Standing
from apps.matches.models import Lineup, LineupPlayer, Match, MatchEvent
from apps.players.models import Player
from apps.teams.models import Team


@pytest.mark.django_db
def test_portal_homepage_renders_live_matches_news_standings_and_ads(client) -> None:
    cache.clear()
    lg = League.objects.create(name="UEFA Champions League", name_ar="دوري أبطال أوروبا", slug="ucl-home", category="continental")
    season = Season.objects.create(league=lg, label="2025-2026", is_current=True)
    t1 = Team.objects.create(name="Real Madrid", name_ar="ريال مدريد", slug="rm-home")
    t2 = Team.objects.create(name="Barcelona", name_ar="برشلونة", slug="fcb-home")
    Standing.objects.create(season=season, team=t1, rank=1, played=10, won=9, drawn=1, lost=0, goal_diff=20, points=28)
    Match.objects.create(
        league=lg, season=season, home_team=t1, away_team=t2,
        kickoff_at=timezone.now(), status=Match.StatusChoices.LIVE,
        minute=67, clock_display="67'", home_score=2, away_score=1,
    )
    Article.objects.create(
        title="قمة نارية في دوري الأبطال الليلة",
        body="تغطية خاصة ومباشرة للمباراة المرتقبة.",
        status=Article.StatusChoices.PUBLISHED,
        is_pinned=True,
        is_breaking=True,
        league=lg,
    )
    AdGlobalSettings.get_solo()
    AdCampaign.objects.create(
        name="Adsterra Header",
        ad_type=AdCampaign.AdTypeChoices.CUSTOM_HTML,
        placement=AdCampaign.PlacementChoices.LEADERBOARD,
        html_code="<div id='test-adsterra-slot'>ADSTERRA_LIVE</div>",
        target_pages="all",
        is_active=True,
    )

    resp = client.get(reverse("portal:home"))
    assert resp.status_code == 200
    html = resp.content.decode("utf-8")
    assert "هزازي سبورت" in html
    assert "قمة نارية في دوري الأبطال الليلة" in html
    assert "ريال مدريد" in html and "برشلونة" in html
    assert "دوري الأبطال والقارية" in html
    assert "ADSTERRA_LIVE" in html


@pytest.mark.django_db
def test_portal_live_scores_api_endpoint(client) -> None:
    cache.clear()
    resp = client.get(reverse("portal:api_live_scores"))
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True
    assert isinstance(data["matches"], list)


@pytest.mark.django_db
def test_portal_matches_center_filters_by_status_category_and_search(client) -> None:
    cache.clear()
    lg = League.objects.create(name="CAF Champions League", name_ar="دوري أبطال أفريقيا", slug="caf-cl", category="continental")
    season = Season.objects.create(league=lg, label="2025-2026", is_current=True)
    t1 = Team.objects.create(name="Al Ahly", name_ar="الأهلي المصري", slug="ahly-mc")
    t2 = Team.objects.create(name="Zamalek", name_ar="الزمالك", slug="zamalek-mc")
    Match.objects.create(
        league=lg, season=season, home_team=t1, away_team=t2,
        kickoff_at=timezone.now(), status=Match.StatusChoices.LIVE,
        minute=55, clock_display="55'", home_score=1, away_score=0,
    )

    resp = client.get(reverse("portal:matches") + "?status=live&category=continental&q=الأهلي")
    assert resp.status_code == 200
    html = resp.content.decode("utf-8")
    assert "الأهلي المصري" in html and "الزمالك" in html
    assert "دوري أبطال أفريقيا" in html


@pytest.mark.django_db
def test_portal_match_detail_renders_lineups_events_h2h_and_standings(client) -> None:
    cache.clear()
    lg = League.objects.create(name="Premier League", name_ar="الدوري الإنجليزي", slug="epl-md", category="first_tier")
    season = Season.objects.create(league=lg, label="2025-2026", is_current=True)
    t1 = Team.objects.create(name="Liverpool", name_ar="ليفربول", slug="liv-md")
    t2 = Team.objects.create(name="Arsenal", name_ar="آرسنال", slug="ars-md")
    p1 = Player.objects.create(name="Mohamed Salah", name_ar="محمد صلاح", team=t1, position="FW")
    m = Match.objects.create(
        league=lg, season=season, home_team=t1, away_team=t2,
        kickoff_at=timezone.now(), status=Match.StatusChoices.LIVE,
        minute=72, clock_display="72'", home_score=2, away_score=1, has_lineups=True,
        stats=[{"name": "الاستحواذ", "home": "58%", "away": "42%"}],
    )
    MatchEvent.objects.create(match=m, minute=33, type=MatchEvent.EventType.GOAL, team=t1, player=p1)
    lu = Lineup.objects.create(match=m, team=t1, formation="4-3-3", coach_name="Arne Slot", is_confirmed=True)
    LineupPlayer.objects.create(lineup=lu, player=p1, shirt_number=11, role="starter", rating=8.4)

    resp = client.get(reverse("portal:match_detail", args=[m.pk]))
    assert resp.status_code == 200
    html = resp.content.decode("utf-8")
    assert "ليفربول" in html and "آرسنال" in html
    assert "محمد صلاح" in html
    assert "4-3-3" in html and "8.4" in html
    assert "الاستحواذ" in html


@pytest.mark.django_db
def test_portal_competitions_directory_and_7_categories(client) -> None:
    cache.clear()
    League.objects.create(name="UEFA Champions League", name_ar="دوري أبطال أوروبا", slug="ucl-dir", category="continental")
    League.objects.create(name="Egypt Cup", name_ar="كأس مصر", slug="eg-cup-dir", category="cup")

    r_all = client.get(reverse("portal:competitions"))
    assert r_all.status_code == 200
    assert "دوري أبطال أوروبا" in r_all.content.decode("utf-8")
    assert "كأس مصر" in r_all.content.decode("utf-8")

    r_cup = client.get(reverse("portal:competitions_category", args=["cup"]))
    assert r_cup.status_code == 200
    html_cup = r_cup.content.decode("utf-8")
    assert "كأس مصر" in html_cup
    assert "دوري أبطال أوروبا" not in html_cup


@pytest.mark.django_db
def test_portal_league_detail_renders_standings_seasons_and_matches(client) -> None:
    cache.clear()
    lg = League.objects.create(name="Saudi Pro League", name_ar="دوري روشن السعودي", slug="spl-det", category="first_tier")
    season = Season.objects.create(league=lg, label="2025-2026", is_current=True)
    t1 = Team.objects.create(name="Al Hilal", name_ar="الهلال", slug="hilal-ld")
    t2 = Team.objects.create(name="Al Nassr", name_ar="النصر", slug="nassr-ld")
    Standing.objects.create(season=season, team=t1, rank=1, played=12, won=11, drawn=1, lost=0, goal_diff=25, points=34, form="WWWWW", zone="ucl")
    Match.objects.create(league=lg, season=season, home_team=t1, away_team=t2, kickoff_at=timezone.now(), status=Match.StatusChoices.FINISHED, home_score=3, away_score=1)

    resp = client.get(reverse("portal:league_detail", args=[lg.slug]))
    assert resp.status_code == 200
    html = resp.content.decode("utf-8")
    assert "دوري روشن السعودي" in html
    assert "الهلال" in html and "النصر" in html
    assert "2025-2026" in html and "34" in html


@pytest.mark.django_db
def test_portal_news_center_filters_and_most_read(client) -> None:
    cache.clear()
    Article.objects.create(
        title="صفقة تاريخية في الميركاتو الصيفي",
        body="تفاصيل انتقال النجم العالمي إلى الدوري السعودي.",
        category=Article.CategoryChoices.TRANSFERS,
        status=Article.StatusChoices.PUBLISHED,
        views_count=540,
    )
    resp = client.get(reverse("portal:news_list") + "?category=transfers&q=صفقة")
    assert resp.status_code == 200
    html = resp.content.decode("utf-8")
    assert "صفقة تاريخية في الميركاتو الصيفي" in html
    assert "الأكثر قراءة" in html


@pytest.mark.django_db
def test_portal_article_detail_renders_blocks_gallery_and_increments_views(client) -> None:
    cache.clear()
    art = Article.objects.create(
        title="تحليل تكتيكي خاص للمباراة",
        slug="tactical-special-art",
        blocks=[
            {"type": "paragraph", "text": "الفقرة الأولى التحليلية."},
            {"type": "heading", "text": "نقطة التحول في الشوط الثاني"},
            {"type": "quote", "text": "الفريق استحق الفوز عن جدارة.", "author": "المدرب"},
        ],
        gallery=[{"url": "/media/editorial/news/sample.webp", "caption": "لقطة حاسمة"}],
        tags="تحليل,تكتيك",
        status=Article.StatusChoices.PUBLISHED,
        views_count=10,
    )
    resp = client.get(reverse("portal:article_detail", args=[art.slug]))
    assert resp.status_code == 200
    html = resp.content.decode("utf-8")
    assert "الفقرة الأولى التحليلية." in html
    assert "نقطة التحول في الشوط الثاني" in html
    assert "الفريق استحق الفوز عن جدارة." in html
    assert "معرض صور الخبر" in html
    art.refresh_from_db()
    assert art.views_count == 11


@pytest.mark.django_db
def test_portal_team_detail_renders_squad_form_and_matches(client) -> None:
    cache.clear()
    lg = League.objects.create(name="La Liga", name_ar="الدوري الإسباني", slug="laliga-tm", category="first_tier")
    season = Season.objects.create(league=lg, label="2025-2026", is_current=True)
    t1 = Team.objects.create(name="Real Madrid", name_ar="ريال مدريد", slug="rm-tm", country="Spain")
    t2 = Team.objects.create(name="Sevilla", name_ar="إشبيلية", slug="sev-tm", country="Spain")
    Player.objects.create(name="Jude Bellingham", name_ar="جود بيلينجهام", team=t1, position="MF", shirt_number=5)
    Match.objects.create(league=lg, season=season, home_team=t1, away_team=t2, kickoff_at=timezone.now(), status=Match.StatusChoices.FINISHED, home_score=2, away_score=0)

    resp = client.get(reverse("portal:team_detail", args=[t1.pk]))
    assert resp.status_code == 200
    html = resp.content.decode("utf-8")
    assert "ريال مدريد" in html
    assert "جود بيلينجهام" in html
    assert "إشبيلية" in html
