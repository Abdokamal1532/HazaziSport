"""Cached context processor for the public user-facing Hazazi Sport portal."""

from typing import Any

from django.core.cache import cache
from django.db.models import Count, Q
from django.http import HttpRequest
from django.utils import timezone

from apps.editorial.models import AdGlobalSettings, Article
from apps.leagues.models import League
from apps.matches.models import Match
from apps.portal.news_service import live_articles_q

COMPETITION_GROUPS_META: list[tuple[str, str, str]] = [
    ("first_tier", "🏆", "الدوريات الممتازة"),
    ("continental", "🌍", "دوري الأبطال والقارية"),
    ("cup", "🥇", "الكؤوس المحلية"),
    ("national", "🏳️", "بطولات المنتخبات"),
    ("second_tier", "🥈", "الدرجة الثانية والثالثة"),
    ("women", "👩", "بطولات السيدات"),
    ("youth", "🌱", "الشباب والناشئين"),
]

_ADMIN_PREFIXES = ("/dashboard/", "/django-admin/", "/accounts/", "/i18n/", "/ads.txt")


def _load_portal_shell_data() -> dict[str, Any]:
    cached = cache.get("portal:shell_data_v1")
    if cached is not None:
        return cached

    now = timezone.now()
    breaking = list(
        Article.objects.filter(live_articles_q(now), is_breaking=True)
        .filter(Q(breaking_until__isnull=True) | Q(breaking_until__gte=now))
        .only("id", "title", "slug", "published_at")
        .order_by("-published_at", "-created_at")[:8]
    )
    live_count = Match.objects.filter(status=Match.StatusChoices.LIVE).count()
    cat_counts = dict(League.objects.values_list("category").annotate(c=Count("id")))
    groups = [
        {"code": code, "icon": icon, "label": label, "count": cat_counts.get(code, 0)}
        for code, icon, label in COMPETITION_GROUPS_META
    ]
    solo = AdGlobalSettings.get_solo()
    data = {
        "portal_breaking_news": breaking,
        "portal_live_count": live_count,
        "portal_competition_groups": groups,
        "portal_ads_enabled": solo.global_enabled,
        "portal_cookie_consent": solo.cookie_consent_enabled,
    }
    cache.set("portal:shell_data_v1", data, 30)
    return data


def portal_context(request: HttpRequest) -> dict[str, Any]:
    """Provide cached portal header/footer/ad state only on public portal routes."""
    if request.path.startswith(_ADMIN_PREFIXES):
        return {}
    ctx = dict(_load_portal_shell_data())
    rm = getattr(request, "resolver_match", None)
    ctx["portal_view_name"] = rm.view_name if rm else ""
    ctx["portal_page_short"] = (rm.url_name or "home") if rm else "home"
    return ctx
