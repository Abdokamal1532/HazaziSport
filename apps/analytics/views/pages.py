"""Dashboard HTML Views for Hazazi Sport Pro Analytics Command Center."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from django.contrib import messages
from django.core.cache import cache
from django.db.models import Count, Q
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone
from django.views.generic import DetailView, ListView, TemplateView

from apps.analytics.geo import country_code_to_flag, country_display_name
from apps.analytics.middleware import URLRedirectMiddleware
from apps.analytics.models import URLRedirect, VisitorSession
from apps.analytics.selectors import get_overview_payload
from apps.analytics.sports_selectors import get_sports_intelligence_payload
from apps.core.mixins import DashboardPermissionMixin


class _AnalyticsBaseView(DashboardPermissionMixin, TemplateView):
    permission_required = "matches.view_match"
    active_tab = "overview"

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        ctx = super().get_context_data(**kwargs)
        ctx["analytics_tab"] = self.active_tab
        return ctx


class AnalyticsOverviewView(_AnalyticsBaseView):
    template_name = "analytics/overview.html"
    active_tab = "overview"

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        ctx = super().get_context_data(**kwargs)
        ctx["initial_overview"] = get_overview_payload(period="7d")
        return ctx


class AnalyticsSportsView(_AnalyticsBaseView):
    template_name = "analytics/sports_content.html"
    active_tab = "sports"

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        ctx = super().get_context_data(**kwargs)
        ctx["initial_sports"] = get_sports_intelligence_payload(period="30d")
        return ctx


class AnalyticsGA4View(_AnalyticsBaseView):
    template_name = "analytics/ga4.html"
    active_tab = "ga4"


class AnalyticsGSCView(_AnalyticsBaseView):
    template_name = "analytics/gsc.html"
    active_tab = "gsc"


class AnalyticsMetaView(_AnalyticsBaseView):
    template_name = "analytics/meta.html"
    active_tab = "meta"


class AnalyticsHealthView(_AnalyticsBaseView):
    template_name = "analytics/health.html"
    active_tab = "health"


class AnalyticsVisitorsView(DashboardPermissionMixin, ListView):
    model = VisitorSession
    template_name = "analytics/visitors.html"
    context_object_name = "visitors"
    permission_required = "matches.view_match"
    paginate_by = 25

    def get_queryset(self):
        qs = VisitorSession.objects.select_related("ip_intel", "user")
        period = self.request.GET.get("period", "all")
        now = timezone.now()
        if period == "today":
            qs = qs.filter(last_seen__gte=now.replace(hour=0, minute=0, second=0, microsecond=0))
        elif period == "7d":
            qs = qs.filter(last_seen__gte=now - timedelta(days=7))
        elif period == "30d":
            qs = qs.filter(last_seen__gte=now - timedelta(days=30))

        if q := (self.request.GET.get("q") or "").strip():
            qs = qs.filter(
                Q(ip_address__icontains=q) | Q(city__icontains=q) | Q(country_name__icontains=q) | Q(landing_page__icontains=q)
            )
        if dev := self.request.GET.get("device"):
            qs = qs.filter(device_type=dev)
        if cc := self.request.GET.get("country"):
            qs = qs.filter(country_code=cc)
        if tier := self.request.GET.get("fan_tier"):
            qs = qs.filter(fan_tier=tier)
        if self.request.GET.get("hide_bots") == "1":
            qs = qs.exclude(device_type=VisitorSession.DeviceType.BOT)
        if self.request.GET.get("hide_vpn") == "1":
            qs = qs.exclude(ip_intel__is_vpn_or_hosting=True)
        return qs.order_by("-last_seen")

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        ctx = super().get_context_data(**kwargs)
        now = timezone.now()
        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        all_qs = VisitorSession.objects.all()
        tot_all = max(1, all_qs.count())
        active_now = all_qs.exclude(device_type=VisitorSession.DeviceType.BOT).filter(last_seen__gte=now - timedelta(minutes=15)).count()
        today_cnt = all_qs.exclude(device_type=VisitorSession.DeviceType.BOT).filter(last_seen__gte=today_start).count()
        vip_cnt = all_qs.filter(fan_tier=VisitorSession.FanTier.VIP).count()
        bot_vpn_cnt = all_qs.filter(Q(device_type=VisitorSession.DeviceType.BOT) | Q(ip_intel__is_vpn_or_hosting=True)).count()
        mob_cnt = all_qs.filter(device_type=VisitorSession.DeviceType.MOBILE).count()

        countries = [
            {"code": (r["country_code"] or "XX").upper(), "flag": country_code_to_flag(r["country_code"] or ""), "name": country_display_name(r["country_code"] or "", r["country_name"] or ""), "count": r["c"], "pct": round(r["c"] / tot_all * 100, 1)}
            for r in all_qs.exclude(country_code="").values("country_code", "country_name").annotate(c=Count("id")).order_by("-c")[:30]
        ]
        devices = [{"device": r["device_type"], "count": r["c"]} for r in all_qs.values("device_type").annotate(c=Count("id")).order_by("-c")]

        ctx["analytics_tab"] = "visitors"
        ctx["total_count"] = self.get_queryset().count()
        ctx["visitor_kpis"] = {
            "active_now": active_now, "today_sessions": today_cnt,
            "vip_pct": round(vip_cnt / tot_all * 100, 1),
            "bot_vpn_pct": round(bot_vpn_cnt / tot_all * 100, 1),
            "mobile_pct": round(mob_cnt / tot_all * 100, 1),
        }
        ctx["visitor_charts"] = {"countries": countries, "devices": devices}
        ctx["top_countries"] = countries[:25]
        for v in ctx["visitors"]:
            cc = (v.ip_intel.country_code if v.ip_intel else "") or v.country_code
            v.flag_emoji = country_code_to_flag(cc)
            v.country_ar = country_display_name(cc, v.country_name)
        return ctx


class AnalyticsJourneyView(DashboardPermissionMixin, DetailView):
    model = VisitorSession
    template_name = "analytics/journey.html"
    context_object_name = "session"
    permission_required = "matches.view_match"

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        ctx = super().get_context_data(**kwargs)
        sess = self.object
        visits = list(sess.page_visits.all().order_by("timestamp"))
        steps = []
        for idx, v in enumerate(visits):
            spent = v.time_on_page_seconds
            if not spent and idx < len(visits) - 1:
                spent = max(0, int((visits[idx + 1].timestamp - v.timestamp).total_seconds()))
            steps.append({"step": idx + 1, "visit": v, "spent": spent or 0})
        ctx["analytics_tab"] = "visitors"
        ctx["steps"] = steps
        ctx["journey_chart"] = {
            "labels": [f"{s['step']}. {s['visit'].get_page_type_display()}" for s in steps[:25]],
            "seconds": [s["spent"] for s in steps[:25]],
        }
        ctx["flag"] = country_code_to_flag(sess.country_code)
        ctx["country_ar"] = country_display_name(sess.country_code, sess.country_name)
        ctx["other_sessions"] = VisitorSession.objects.filter(ip_address=sess.ip_address).exclude(pk=sess.pk)[:6]
        return ctx


class AnalyticsRedirectsView(_AnalyticsBaseView):
    template_name = "analytics/redirects.html"
    active_tab = "redirects"

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        ctx = super().get_context_data(**kwargs)
        rules = list(URLRedirect.objects.all())
        ctx["redirects"] = rules
        ctx["prefill_old_path"] = (self.request.GET.get("old_path") or "").strip()
        ctx["total_redirects"] = len(rules)
        ctx["active_redirects"] = sum(1 for r in rules if r.is_active)
        ctx["total_hits"] = sum(r.hit_count for r in rules)
        ctx["top_redirects_chart"] = {
            "labels": [r.old_path[:32] for r in rules[:10]],
            "hits": [r.hit_count for r in rules[:10]],
        }
        return ctx

    def post(self, request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponse:
        old_p = (request.POST.get("old_path") or "").strip()
        new_p = (request.POST.get("new_path") or "").strip()
        code = 302 if request.POST.get("status_code") == "302" else 301
        note = (request.POST.get("note") or "").strip()[:255]
        if not old_p or not new_p:
            messages.error(request, "يجب إدخال المسار القديم والرابط الجديد.")
            return redirect("analytics:redirects")
        if not old_p.startswith("/"):
            old_p = "/" + old_p
        if old_p == new_p:
            messages.error(request, "لا يمكن أن يكون المسار القديم والرابط الجديد متطابقين.")
            return redirect("analytics:redirects")
        URLRedirect.objects.update_or_create(
            old_path=old_p,
            defaults={"new_path": new_p, "status_code": code, "is_active": True, "note": note},
        )
        cache.delete(URLRedirectMiddleware.CACHE_KEY)
        messages.success(request, f"تم حفظ التحويل ({code}): {old_p} → {new_p}")
        return redirect("analytics:redirects")


def analytics_redirect_toggle(request: HttpRequest, pk: int) -> HttpResponse:
    if not (request.user.is_authenticated and request.user.is_staff) or request.method != "POST":
        return HttpResponse("Forbidden", status=403)
    obj = get_object_or_404(URLRedirect, pk=pk)
    obj.is_active = not obj.is_active
    obj.save(update_fields=["is_active", "updated_at"])
    cache.delete(URLRedirectMiddleware.CACHE_KEY)
    messages.success(request, f"تم {'تفعيل' if obj.is_active else 'إيقاف'} التحويل {obj.old_path}.")
    return redirect("analytics:redirects")


def analytics_redirect_delete(request: HttpRequest, pk: int) -> HttpResponse:
    if not (request.user.is_authenticated and request.user.is_staff) or request.method != "POST":
        return HttpResponse("Forbidden", status=403)
    obj = get_object_or_404(URLRedirect, pk=pk)
    obj.delete()
    cache.delete(URLRedirectMiddleware.CACHE_KEY)
    messages.info(request, "تم حذف قاعدة التحويل بنجاح.")
    return redirect("analytics:redirects")
