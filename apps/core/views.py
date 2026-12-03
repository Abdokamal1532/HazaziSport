"""Core views for the Hazazi Sport Dashboard Command Center (Editorial & Fan Pulse)."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from django.db.models import Count
from django.utils import timezone
from django.views.generic import RedirectView, TemplateView

from apps.analytics.fan_models import FanFavorite, FanProfile, FanSearchLog
from apps.core.mixins import DashboardLoginMixin
from apps.editorial.models import Article
from apps.matches.models import Match


class RootRedirectView(RedirectView):
    """Redirect root URL directly to the Sports Content dashboard."""

    pattern_name = "core:dashboard"


class DashboardHomeView(DashboardLoginMixin, TemplateView):
    """Executive Dashboard landing view with live Editorial & Fan Pulse telemetry."""

    template_name = "core/dashboard_home.html"

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        ctx = super().get_context_data(**kwargs)
        now = timezone.now()
        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        week_ago = now - timedelta(days=7)

        pub_qs = Article.objects.filter(status=Article.StatusChoices.PUBLISHED)
        ctx["kpi_published_total"] = pub_qs.count()
        ctx["kpi_published_today"] = pub_qs.filter(published_at__gte=today_start).count()
        ctx["kpi_drafts_count"] = Article.objects.filter(status=Article.StatusChoices.DRAFT).count()
        ctx["kpi_live_matches"] = Match.objects.filter(
            status__in=[Match.StatusChoices.LIVE, Match.StatusChoices.HALFTIME], is_hidden=False
        ).count()
        ctx["kpi_fans_total"] = FanProfile.objects.count()

        ctx["top_articles"] = list(
            pub_qs.only("id", "title", "slug", "category", "views_count", "reading_time_minutes", "published_at")
            .order_by("-views_count", "-published_at")[:5]
        )
        ctx["latest_articles"] = list(
            Article.objects.only("id", "title", "slug", "status", "category", "published_at", "created_at")
            .order_by("-created_at")[:5]
        )
        auto_qs = Article.objects.exclude(source_url__isnull=True).exclude(source_url="")
        ctx["auto_news_today"] = auto_qs.filter(created_at__gte=today_start).count()
        ctx["auto_news_last"] = auto_qs.only("id", "title", "created_at", "status").order_by("-created_at").first()

        ctx["hot_searches"] = list(
            FanSearchLog.objects.filter(searched_at__gte=week_ago)
            .values("query")
            .annotate(hits=Count("id"))
            .order_by("-hits")[:6]
        )
        ctx["hot_favorites"] = list(
            FanFavorite.objects.filter(is_active=True)
            .exclude(title="")
            .values("kind", "title")
            .annotate(hits=Count("id"))
            .order_by("-hits")[:6]
        )
        return ctx
