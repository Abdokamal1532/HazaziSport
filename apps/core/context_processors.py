"""Context processors providing shared dashboard navigation and live badge count."""

from typing import Any

from django.http import HttpRequest
from django.urls import NoReverseMatch, reverse
from django.utils.translation import gettext as _


def _get_live_matches_count() -> int:
    try:
        from apps.matches.selectors.match_list import count_live_matches

        return count_live_matches()
    except Exception:
        return 0


def _safe_reverse(url_name: str) -> str:
    try:
        return reverse(url_name)
    except NoReverseMatch:
        return "#"


def dashboard_context(request: HttpRequest) -> dict[str, Any]:
    """Provide sidebar navigation items, active route name, and live count."""
    resolver = getattr(request, "resolver_match", None)
    active_view = resolver.view_name if resolver else ""
    live_count = _get_live_matches_count()

    sports_nav = [
        {
            "key": "matches",
            "label": _("إدارة المباريات"),
            "icon": "calendar",
            "url": _safe_reverse("matches:list"),
            "url_names": {"matches:list", "matches:create", "matches:edit"},
            "live_count": live_count,
        },
        {
            "key": "match_details",
            "label": _("تفاصيل المباراة"),
            "icon": "trophy",
            "url": _safe_reverse("matches:detail_select"),
            "url_names": {"matches:detail_select", "matches:detail"},
        },
        {
            "key": "teams",
            "label": _("الفرق"),
            "icon": "shield",
            "url": _safe_reverse("teams:list"),
            "url_names": {"teams:list", "teams:detail", "teams:create", "teams:edit"},
        },
        {
            "key": "leagues",
            "label": _("الدوريات والترتيب"),
            "icon": "award",
            "url": _safe_reverse("leagues:list"),
            "url_names": {"leagues:list", "leagues:standings"},
        },
        {
            "key": "players",
            "label": _("اللاعبون"),
            "icon": "users",
            "url": _safe_reverse("players:list"),
            "url_names": {"players:list", "players:detail", "players:create", "players:edit"},
        },
        {
            "key": "sync",
            "label": _("مركز الجلب API"),
            "icon": "cpu",
            "url": _safe_reverse("sync:center"),
            "url_names": {"sync:center"},
        },
    ]

    for item in sports_nav:
        item["is_active"] = active_view in item["url_names"]

    return {
        "sports_nav": sports_nav,
        "live_matches_count": live_count,
        "active_view_name": active_view,
    }
