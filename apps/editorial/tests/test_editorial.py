"""Unit & integration tests for apps.editorial (News, Rich Editor, Ads Manager, Media & APIs)."""

import json
from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from apps.editorial.models import AdCampaign, AdGlobalSettings, Article, ArticleRevision
from apps.leagues.models import League
from apps.teams.models import Team


@pytest.mark.django_db
def test_editorial_pages_and_crud_smoke(client) -> None:
    user = get_user_model().objects.create_superuser("ed_admin", "ed@hazazi.com", "Pass@2026!")
    client.force_login(user)

    for url_name in (
        "editorial:news_list",
        "editorial:news_create",
        "editorial:ads_list",
        "editorial:ad_create",
        "editorial:media_list",
    ):
        assert client.get(reverse(url_name)).status_code == 200

    # Create breaking & pinned article via POST
    resp = client.post(
        reverse("editorial:news_create"),
        {
            "title": "قمة الرياض تشتعل في دوري روشن",
            "body": "تفاصيل شاملة عن قمة الهلال والنصر في الجولة الحالية.",
            "category": Article.CategoryChoices.BREAKING,
            "status": Article.StatusChoices.PUBLISHED,
            "is_breaking": "on",
            "is_pinned": "on",
            "pin_order": 1,
        },
    )
    assert resp.status_code == 302
    art = Article.objects.get(title="قمة الرياض تشتعل في دوري روشن")
    assert art.is_breaking is True
    assert ArticleRevision.objects.filter(article=art).count() == 1

    # News Connect-Ready JSON API
    api_news = client.get(reverse("editorial:api_news") + "?breaking=1&homepage=1")
    assert api_news.status_code == 200
    assert api_news.json()["count"] == 1

    # Create AdCampaign & verify Ads API + click tracking + /ads.txt
    ad_resp = client.post(
        reverse("editorial:ad_create"),
        {
            "name": "بانر قمة الجولة",
            "advertiser_name": "Hazazi Sponsor",
            "ad_type": AdCampaign.AdTypeChoices.CUSTOM_BANNER,
            "placement": AdCampaign.PlacementChoices.LEADERBOARD,
            "dimensions": "728x90",
            "in_article_paragraph": 2,
            "target_url": "https://example.com/promo",
            "target_pages": "all",
            "target_countries": "SA,EG",
            "devices_choices": ["desktop", "mobile"],
            "is_active": "on",
            "priority": 1,
            "weight": 100,
            "pricing_model": AdCampaign.PricingChoices.FIXED,
            "budget_usd": "500.00",
        },
    )
    assert ad_resp.status_code == 302
    ad = AdCampaign.objects.get(name="بانر قمة الجولة")
    assert ad.dimensions == "728x90"
    assert client.get(reverse("editorial:ad_preview", args=[ad.pk])).status_code == 200

    api_ads = client.get(reverse("editorial:api_ads") + "?placement=leaderboard&device=mobile&country=SA&track=1")
    assert api_ads.status_code == 200
    assert api_ads.json()["count"] == 1

    click_resp = client.post(reverse("editorial:api_ad_click", args=[ad.pk]))
    assert click_resp.status_code == 200
    ad.refresh_from_db()
    assert ad.impressions == 1 and ad.clicks == 1 and ad.ctr == 100.0

    # /ads.txt endpoint
    AdGlobalSettings.get_solo()
    txt_resp = client.get(reverse("ads_txt"))
    assert txt_resp.status_code == 200
    assert "Hazazi Sport" in txt_resp.content.decode()


@pytest.mark.django_db
def test_article_homepage_expiry_logic() -> None:
    now = timezone.now()
    active_art = Article.objects.create(
        title="خبر نشط",
        body="محتوى الخبر",
        status=Article.StatusChoices.PUBLISHED,
        published_at=now - timedelta(hours=1),
        homepage_until=now + timedelta(hours=5),
    )
    expired_art = Article.objects.create(
        title="خبر منتهي من الرئيسية",
        body="محتوى قديم",
        status=Article.StatusChoices.PUBLISHED,
        published_at=now - timedelta(days=3),
        homepage_until=now - timedelta(hours=2),
    )
    assert active_art.is_live_on_homepage is True
    assert expired_art.is_live_on_homepage is False


@pytest.mark.django_db
def test_lookup_api_10_per_page_and_search(client) -> None:
    user = get_user_model().objects.create_superuser("lk_admin", "lk@hazazi.com", "Pass@2026!")
    client.force_login(user)

    League.objects.bulk_create([
        League(name=f"League {i:02d}", name_ar=f"دوري {i:02d}", slug=f"league-{i:02d}", country="SA") for i in range(13)
    ])
    Team.objects.create(name="Al Hilal", name_ar="الهلال السعودي", country="SA")

    # Page 1 returns strictly 10 items with has_more=True
    r1 = client.get(reverse("editorial:api_lookup", args=["league"]) + "?page=1")
    assert r1.status_code == 200
    d1 = r1.json()
    assert len(d1["items"]) == 10
    assert d1["has_more"] is True

    # Page 2 returns remaining 3 items with has_more=False
    r2 = client.get(reverse("editorial:api_lookup", args=["league"]) + "?page=2")
    d2 = r2.json()
    assert len(d2["items"]) == 3
    assert d2["has_more"] is False

    # Search works in Arabic & English across teams
    rt = client.get(reverse("editorial:api_lookup", args=["team"]) + "?q=الهلال")
    assert rt.status_code == 200
    assert len(rt.json()["items"]) == 1
    assert rt.json()["items"][0]["label"] == "الهلال السعودي"


@pytest.mark.django_db
def test_multiblock_and_gallery_article_save(client) -> None:
    user = get_user_model().objects.create_superuser("blk_admin", "blk@hazazi.com", "Pass@2026!")
    client.force_login(user)

    blocks = [
        {"type": "paragraph", "text": "الفقرة الأولى من التقرير الرياضي."},
        {"type": "heading", "text": "تفاصيل الشوط الثاني"},
        {"type": "paragraph", "text": "الفقرة الثانية مع تفاصيل الأهداف."},
        {"type": "image", "url": "/media/editorial/news/sample.webp", "caption": "فرحة الهدف"},
    ]
    gallery = [
        {"url": "/media/editorial/news/g1.webp", "caption": "لقطة 1"},
        {"url": "/media/editorial/news/g2.webp", "caption": "لقطة 2"},
    ]

    resp = client.post(
        reverse("editorial:news_create"),
        {
            "title": "تقرير متعدد الفقرات والصور",
            "blocks_json": json.dumps(blocks, ensure_ascii=False),
            "gallery_json": json.dumps(gallery, ensure_ascii=False),
            "category": Article.CategoryChoices.TACTICS,
            "status": Article.StatusChoices.PUBLISHED,
        },
    )
    assert resp.status_code == 302
    art = Article.objects.get(title="تقرير متعدد الفقرات والصور")
    assert len(art.blocks) == 4
    assert len(art.gallery) == 2
    assert "الفقرة الأولى" in art.body and "## تفاصيل الشوط الثاني" in art.body

    api = client.get(reverse("editorial:api_news"))
    payload = api.json()["articles"][0]
    assert len(payload["blocks"]) == 4
    assert len(payload["gallery"]) == 2
