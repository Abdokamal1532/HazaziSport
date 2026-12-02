"""Unit tests for Hazazi Sport Pro Analytics Suite (tracking, redirects, beacon, sports intel & views)."""

import json

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.urls import reverse

from apps.analytics.middleware import URLRedirectMiddleware
from apps.analytics.models import PageVisit, URLRedirect, VisitorSession


@pytest.mark.django_db
def test_first_party_tracking_and_beacon(client) -> None:
    cache.clear()
    resp = client.get(
        reverse("portal:home"),
        HTTP_USER_AGENT="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/125.0",
        HTTP_X_VERCEL_IP_COUNTRY="EG",
        HTTP_X_VERCEL_IP_CITY="Cairo",
    )
    assert resp.status_code == 200
    sess = VisitorSession.objects.first()
    assert sess is not None
    assert sess.country_code == "EG"
    assert sess.city == "Cairo"
    assert PageVisit.objects.filter(session=sess, page_type=PageVisit.PageType.HOME).exists()

    # Beacon updates stay time
    b_resp = client.post(
        "/api/analytics/track-time/",
        data=json.dumps({"path": "/", "duration_seconds": 65}),
        content_type="application/json",
        HTTP_USER_AGENT="Mozilla/5.0 Chrome/125.0",
    )
    assert b_resp.status_code == 200
    assert b_resp.json()["seconds"] >= 65


@pytest.mark.django_db
def test_url_redirect_middleware_and_hit_counter(client) -> None:
    cache.delete(URLRedirectMiddleware.CACHE_KEY)
    rule = URLRedirect.objects.create(old_path="/old-broken-news/", new_path="/news/", status_code=301, is_active=True)
    resp = client.get("/old-broken-news/")
    assert resp.status_code == 301
    assert resp["Location"] == "/news/"
    rule.refresh_from_db()
    assert rule.hit_count == 1


@pytest.mark.django_db
def test_analytics_dashboard_pages_and_apis_for_staff(client) -> None:
    User = get_user_model()
    admin = User.objects.create_superuser(username="an_admin", email="an@test.com", password="pass")
    client.force_login(admin)

    for name in (
        "analytics:overview",
        "analytics:sports",
        "analytics:visitors",
        "analytics:ga4",
        "analytics:gsc",
        "analytics:meta",
        "analytics:health",
        "analytics:redirects",
    ):
        assert client.get(reverse(name)).status_code == 200

    ov = client.get(reverse("analytics:api_overview") + "?period=7d")
    assert ov.status_code == 200 and "kpis" in ov.json()

    sp = client.get(reverse("analytics:api_sports") + "?period=30d")
    assert sp.status_code == 200 and "catalog" in sp.json()

    csv_r = client.get(reverse("analytics:export_csv") + "?kind=overview&period=7d")
    assert csv_r.status_code == 200 and "text/csv" in csv_r["Content-Type"]
