"""Context processors providing shared dashboard navigation, live count, and 100% dynamic categories."""

from typing import Any
from urllib.parse import urlencode

from django.db.models import Count, Q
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


def _build_dynamic_category_nav(request: HttpRequest, matches_url: str, players_url: str) -> list[dict[str, Any]]:
    """Query DB dynamically for active league tiers, top regions, and injured players (ZERO static lists)."""
    items: list[dict[str, Any]] = []
    try:
        from apps.leagues.models import League
        from apps.players.models import Player

        label_map = dict(League.CategoryChoices.choices)
        active_cat = (request.GET.get("category") or "").strip()
        active_region = (request.GET.get("region") or "").strip()

        for row in League.objects.values("category").annotate(total=Count("id")).order_by("-total"):
            code = row["category"]
            if code in label_map:
                items.append({
                    "label": str(label_map[code]),
                    "icon": "award",
                    "url": f"{matches_url}?{urlencode({'category': code})}",
                    "count": row["total"],
                    "is_active": active_cat == code,
                })

        for row in (
            League.objects.exclude(country_name="")
            .values("country_name")
            .annotate(total=Count("id"))
            .order_by("-total")[:6]
        ):
            reg = row["country_name"]
            items.append({
                "label": reg,
                "icon": "globe",
                "url": f"{matches_url}?{urlencode({'region': reg})}",
                "count": row["total"],
                "is_active": active_region == reg,
            })

        injured_n = Player.objects.filter(Q(injury_status__gt="") | Q(injury_reason__gt="")).count()
        if injured_n > 0:
            items.append({
                "label": _("الإصابات والغيابات"),
                "icon": "refresh-cw",
                "url": f"{players_url}?injured=1",
                "count": injured_n,
                "is_active": request.GET.get("injured") == "1",
            })
    except Exception:
        return []
    return items


def dashboard_context(request: HttpRequest) -> dict[str, Any]:
    """Provide sidebar navigation items, active route name, live count, and dynamic DB categories."""
    resolver = getattr(request, "resolver_match", None)
    active_view = resolver.view_name if resolver else ""
    live_count = _get_live_matches_count()
    matches_url = _safe_reverse("matches:list")
    players_url = _safe_reverse("players:list")

    sports_nav = [
        {"key": "matches", "label": _("إدارة المباريات"), "icon": "calendar", "url": matches_url, "url_names": {"matches:list", "matches:create", "matches:edit"}, "live_count": live_count},
        {"key": "match_details", "label": _("تفاصيل المباراة"), "icon": "trophy", "url": _safe_reverse("matches:detail_select"), "url_names": {"matches:detail_select", "matches:detail"}},
        {"key": "teams", "label": _("الفرق"), "icon": "shield", "url": _safe_reverse("teams:list"), "url_names": {"teams:list", "teams:detail", "teams:create", "teams:edit"}},
        {"key": "leagues", "label": _("الدوريات والترتيب"), "icon": "award", "url": _safe_reverse("leagues:list"), "url_names": {"leagues:list", "leagues:standings"}},
        {"key": "players", "label": _("اللاعبون"), "icon": "users", "url": players_url, "url_names": {"players:list", "players:detail", "players:create", "players:edit"}},
        {"key": "sync", "label": _("مركز الجلب API"), "icon": "cpu", "url": _safe_reverse("sync:center"), "url_names": {"sync:center"}},
    ]
    for item in sports_nav:
        item["is_active"] = active_view in item["url_names"]

    return {
        "sports_nav": sports_nav,
        "category_nav": _build_dynamic_category_nav(request, matches_url, players_url),
        "live_matches_count": live_count,
        "active_view_name": active_view,
    }
