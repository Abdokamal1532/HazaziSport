"""Admin Fan CRM views: Full Directory of Zero-Login Fan Profiles + Permanent Soft-Delete Archive."""

from __future__ import annotations

from typing import Any

from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.views.generic import TemplateView

from apps.analytics.fan_models import FanActivity, FanFavorite, FanProfile, FanSearchLog
from apps.analytics.geo import country_code_to_flag
from apps.analytics.services.fan_service import build_fan_stats
from apps.core.mixins import DashboardPermissionMixin


class AnalyticsFansListView(DashboardPermissionMixin, TemplateView):
    """Admin CRM listing all persistent FanProfiles + Top Favorites, Top Searches & Governorates."""

    permission_required = "matches.view_match"
    template_name = "analytics/fans.html"

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        ctx = super().get_context_data(**kwargs)
        q = (self.request.GET.get("q") or "").strip()
        tier = (self.request.GET.get("tier") or "").strip()
        cc = (self.request.GET.get("cc") or "").strip().upper()

        qs = FanProfile.objects.annotate(
            fav_cnt=Count("favorites", filter=Q(favorites__is_active=True), distinct=True),
            act_cnt=Count("activities", distinct=True),
            search_cnt=Count("searches", distinct=True),
        )
        if q:
            qs = qs.filter(
                Q(nickname__icontains=q) | Q(sync_code__icontains=q)
                | Q(city__icontains=q) | Q(region__icontains=q) | Q(last_ip__icontains=q),
            )
        if tier:
            qs = qs.filter(fan_tier=tier)
        if cc:
            qs = qs.filter(country_code=cc)

        page_obj = Paginator(qs.order_by("-last_seen"), 25).get_page(self.request.GET.get("page", 1))
        for f in page_obj:
            f.flag = country_code_to_flag(f.country_code)

        top_favs = list(
            FanFavorite.objects.filter(is_active=True)
            .values("kind", "title", "url")
            .annotate(fans_count=Count("fan", distinct=True))
            .order_by("-fans_count")[:10],
        )
        top_searches = list(
            FanSearchLog.objects.values("query")
            .annotate(hits=Count("id"))
            .order_by("-hits")[:12],
        )
        top_regions = list(
            FanProfile.objects.exclude(region="")
            .values("country_name", "region")
            .annotate(fans_count=Count("id"))
            .order_by("-fans_count")[:10],
        )

        ctx.update({
            "analytics_tab": "fans",
            "page_obj": page_obj,
            "q": q, "tier": tier, "cc": cc,
            "total_fans": FanProfile.objects.count(),
            "vip_fans": FanProfile.objects.filter(fan_tier__in=[FanProfile.Tier.VIP, FanProfile.Tier.PASSIONATE]).count(),
            "total_favs": FanFavorite.objects.filter(is_active=True).count(),
            "total_searches": FanSearchLog.objects.count(),
            "archived_deleted": FanActivity.objects.filter(hidden_by_fan=True).count() + FanSearchLog.objects.filter(hidden_by_fan=True).count(),
            "top_favs": top_favs,
            "top_searches": top_searches,
            "top_regions": top_regions,
            "tier_choices": FanProfile.Tier.choices,
        })
        return ctx


class AnalyticsFanDetailView(DashboardPermissionMixin, TemplateView):
    """Admin Intelligence Dossier for a single FanProfile (including items soft-deleted by the fan)."""

    permission_required = "matches.view_match"
    template_name = "analytics/fan_detail.html"

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        ctx = super().get_context_data(**kwargs)
        fan = get_object_or_404(FanProfile, pk=kwargs["pk"])
        ctx.update({
            "analytics_tab": "fans",
            "fan": fan,
            "fan_stats": build_fan_stats(fan),
            "all_favorites": list(FanFavorite.objects.filter(fan=fan).order_by("-is_active", "-created_at")),
            "all_activities": list(FanActivity.objects.filter(fan=fan).order_by("-visited_at")[:150]),
            "all_searches": list(FanSearchLog.objects.filter(fan=fan).order_by("-searched_at")[:80]),
        })
        return ctx
