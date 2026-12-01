"""Context processors providing shared dashboard navigation, collapsible 7-category competitions, and live count."""

from typing import Any

from django.core.cache import cache
from django.http import HttpRequest
from django.urls import NoReverseMatch, reverse
from django.utils.translation import gettext as _

SIDEBAR_CACHE_KEY = "dashboard_sidebar_stats_v1"
SIDEBAR_CACHE_TTL = 20

_COMPETITION_GROUPS: tuple[tuple[str, str, str], ...] = (
    ("first_tier", "🏟️", "الدوريات الممتازة"),
    ("second_tier", "📊", "الدرجة الثانية والأدنى"),
    ("cup", "🏆", "الكؤوس المحلية والسوبر"),
    ("continental", "🌍", "البطولات القارية للأندية"),
    ("national", "🏳️", "بطولات المنتخبات"),
    ("women", "👩", "كرة السيدات"),
    ("youth", "🌱", "الشباب والناشئين"),
)


def _get_live_matches_count() -> int:
    """Fetch & cache live matches count (20s TTL) to avoid extra remote DB round-trips."""
    cached = cache.get(SIDEBAR_CACHE_KEY)
    if cached is not None:
        return int(cached.get("live_count", 0)) if isinstance(cached, dict) else int(cached)
    try:
        from apps.matches.selectors.match_list import count_live_matches

        cnt = count_live_matches()
        cache.set(SIDEBAR_CACHE_KEY, {"live_count": cnt}, SIDEBAR_CACHE_TTL)
        return cnt
    except Exception:
        return 0


def _safe_reverse(url_name: str) -> str:
    try:
        return reverse(url_name)
    except NoReverseMatch:
        return "#"


def dashboard_context(request: HttpRequest) -> dict[str, Any]:
    """Provide clean sidebar navigation, 7-category collapsible competitions menu (0 DB queries), and live count."""
    resolver = getattr(request, "resolver_match", None)
    active_view = resolver.view_name if resolver else ""
    live_count = _get_live_matches_count()
    leagues_url = _safe_reverse("leagues:list")
    active_cat = (request.GET.get("category") or "").strip() if active_view == "leagues:list" else ""

    sports_nav = [
        {"key": "matches", "label": _("إدارة المباريات"), "icon": "calendar", "url": _safe_reverse("matches:list"), "url_names": {"matches:list", "matches:create", "matches:edit"}, "live_count": live_count},
        {"key": "match_details", "label": _("تفاصيل المباراة"), "icon": "trophy", "url": _safe_reverse("matches:detail_select"), "url_names": {"matches:detail_select", "matches:detail"}},
        {"key": "teams", "label": _("الفرق"), "icon": "shield", "url": _safe_reverse("teams:list"), "url_names": {"teams:list", "teams:detail", "teams:create", "teams:edit"}},
        {"key": "players", "label": _("اللاعبون"), "icon": "users", "url": _safe_reverse("players:list"), "url_names": {"players:list", "players:detail", "players:create", "players:edit"}},
        {"key": "sync", "label": _("مركز الجلب API"), "icon": "cpu", "url": _safe_reverse("sync:center"), "url_names": {"sync:center"}},
    ]
    for item in sports_nav:
        item["is_active"] = active_view in item["url_names"]

    competitions_nav = [
        {
            "key": code,
            "emoji": emoji,
            "label": _(label),
            "url": f"{leagues_url}?category={code}",
            "is_active": active_view == "leagues:list" and active_cat == code,
        }
        for code, emoji, label in _COMPETITION_GROUPS
    ]

    editorial_nav = [
        {"key": "news", "label": _("الأخبار"), "icon": "file-text", "url": _safe_reverse("editorial:news_list"), "url_names": {"editorial:news_list"}},
        {"key": "news_editor", "label": _("محرر الخبر"), "icon": "edit-3", "url": _safe_reverse("editorial:news_create"), "url_names": {"editorial:news_create", "editorial:news_edit"}},
        {"key": "ads", "label": _("الإعلانات"), "icon": "megaphone", "url": _safe_reverse("editorial:ads_list"), "url_names": {"editorial:ads_list", "editorial:ad_create", "editorial:ad_edit"}},
        {"key": "media", "label": _("مكتبة الوسائط"), "icon": "image", "url": _safe_reverse("editorial:media_list"), "url_names": {"editorial:media_list"}},
    ]
    for item in editorial_nav:
        item["is_active"] = active_view in item["url_names"]

    return {
        "sports_nav": sports_nav,
        "editorial_nav": editorial_nav,
        "competitions_nav": competitions_nav,
        "competitions_all_url": leagues_url,
        "competitions_active": active_view in {"leagues:list", "leagues:cups", "leagues:standings", "leagues:edit"},
        "live_matches_count": live_count,
        "active_view_name": active_view,
    }
