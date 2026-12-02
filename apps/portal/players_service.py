"""Cached Top Stars selector for Homepage + Fast Paginated /players/ Directory View."""

from __future__ import annotations

from typing import Any

from django.core.cache import cache
from django.core.paginator import Paginator
from django.db.models import Q
from django.urls import reverse
from django.views.generic import TemplateView

from apps.players.models import Player

_ARAB_NATIONALITIES = [
    "Egypt", "Morocco", "Algeria", "Tunisia", "Saudi Arabia", "Iraq", "Jordan",
    "Qatar", "United Arab Emirates", "Syria", "Lebanon", "Palestine", "Libya",
    "Oman", "Bahrain", "Kuwait", "Sudan", "Mauritania", "Yemen", "Comoros",
    "EG", "MA", "DZ", "TN", "SA", "IQ", "JO", "QA", "AE", "SY", "LB", "PS", "LY",
]

_POS_LABELS_AR = {"GK": "حارس مرمى", "DF": "مدافع", "MF": "خط وسط", "FW": "مهاجم"}


def format_market_value(val: int | None) -> str:
    if not val or val <= 0:
        return ""
    if val >= 1_000_000:
        num = val / 1_000_000
        return f"€{num:.1f}M" if num < 10 else f"€{int(round(num))}M"
    if val >= 1_000:
        return f"€{int(round(val / 1_000))}K"
    return f"€{val}"


def _serialize_player(p: Player) -> dict[str, Any]:
    return {
        "id": p.pk,
        "name": p.name_ar or p.name,
        "en_name": p.name,
        "avatar_url": p.avatar_url,
        "initials": (p.name or "P")[:2].upper(),
        "position_label": _POS_LABELS_AR.get(p.position, p.get_position_display() or ""),
        "shirt_number": p.shirt_number,
        "nationality": p.nationality or "",
        "market_value_fmt": format_market_value(p.market_value),
        "user_count": p.user_count or 0,
        "team_name": (p.team.name_ar or p.team.name) if p.team else "",
        "team_logo": p.team.logo_url if p.team else "",
        "url": reverse("portal:player_detail", args=[p.pk]),
    }


def _base_players_qs():
    return Player.objects.select_related("team").only(
        "id", "name", "name_ar", "sofascore_id", "photo", "thumb", "cutout_url",
        "position", "shirt_number", "nationality", "market_value", "user_count",
        "team__id", "team__name", "team__name_ar", "team__logo_url",
    )


def get_home_stars_data() -> dict[str, Any]:
    """10-minute cached Top Stars payload (Popular / Most Valuable / Arab Stars) for Homepage."""
    cache_key = "portal:home_stars_v1"
    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    base = _base_players_qs().exclude(sofascore_id__isnull=True).exclude(sofascore_id="")
    popular = [_serialize_player(p) for p in base.order_by("-user_count", "-market_value", "id")[:16]]
    valuable = [_serialize_player(p) for p in base.filter(market_value__gt=0).order_by("-market_value", "-user_count")[:16]]
    arab = [
        _serialize_player(p)
        for p in base.filter(nationality__in=_ARAB_NATIONALITIES).order_by("-user_count", "-market_value")[:16]
    ]
    data = {"stars_popular": popular, "stars_valuable": valuable, "stars_arab": arab}
    cache.set(cache_key, data, 600)
    return data


class PortalPlayersDirectoryView(TemplateView):
    """Fast paginated public Players Directory with instant search, sort & position filters."""

    template_name = "portal/players_directory.html"

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        ctx = super().get_context_data(**kwargs)
        q = (self.request.GET.get("q") or "").strip()
        pos = (self.request.GET.get("pos") or "").strip().upper()
        sort = (self.request.GET.get("sort") or "popular").strip().lower()
        arab = self.request.GET.get("arab") == "1"

        qs = _base_players_qs()
        if q:
            qs = qs.filter(
                Q(name__icontains=q)
                | Q(name_ar__icontains=q)
                | Q(team__name__icontains=q)
                | Q(team__name_ar__icontains=q)
            )
        if pos in _POS_LABELS_AR:
            qs = qs.filter(position=pos)
        if arab:
            qs = qs.filter(nationality__in=_ARAB_NATIONALITIES)

        if sort == "value":
            qs = qs.order_by("-market_value", "-user_count", "id")
        elif sort == "name":
            qs = qs.order_by("name_ar", "name")
        else:
            qs = qs.order_by("-user_count", "-market_value", "id")

        page_obj = Paginator(qs, 24).get_page(self.request.GET.get("page", 1))
        players = [_serialize_player(p) for p in page_obj.object_list]
        ctx.update({
            "portal_page_short": "players",
            "players": players,
            "page_obj": page_obj,
            "q": q,
            "pos": pos,
            "sort": sort,
            "arab": arab,
        })
        return ctx
