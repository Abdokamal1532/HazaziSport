"""Ads Manager views: Visual Placement Map, CRUD with mouse-click picker, Kill Switch & ads.txt."""

from typing import Any

from django.contrib import messages
from django.db.models import Count, Q, Sum
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.utils.translation import gettext as _
from django.views import View
from django.views.generic import CreateView, ListView, UpdateView

from apps.core.mixins import AuditedFormMixin, DashboardPermissionMixin, PerPageMixin
from apps.editorial.forms import AdCampaignForm, AdGlobalSettingsForm
from apps.editorial.models import AdCampaign, AdGlobalSettings
from apps.editorial.services import PLACEMENT_SPECS, toggle_ad_active


class AdsListView(DashboardPermissionMixin, PerPageMixin, ListView):
    model = AdCampaign
    template_name = "editorial/ads_list.html"
    context_object_name = "ads"
    paginate_by = 20
    permission_required = "editorial.view_adcampaign"

    def get_queryset(self):
        qs = AdCampaign.objects.select_related("target_league").only(
            "id", "name", "advertiser_name", "ad_type", "placement", "dimensions",
            "devices", "target_pages", "target_countries", "is_active", "priority", "ab_group",
            "impressions", "clicks", "revenue_usd", "start_at", "end_at",
            "target_league__id", "target_league__name", "target_league__name_ar",
        )
        q = (self.request.GET.get("q") or "").strip()
        placement = (self.request.GET.get("placement") or "").strip()
        ad_type = (self.request.GET.get("ad_type") or "").strip()
        if q:
            qs = qs.filter(Q(name__icontains=q) | Q(advertiser_name__icontains=q) | Q(target_countries__icontains=q))
        if placement:
            qs = qs.filter(placement=placement)
        if ad_type:
            qs = qs.filter(ad_type=ad_type)
        return qs

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        ctx = super().get_context_data(**kwargs)
        solo = AdGlobalSettings.get_solo()
        agg = AdCampaign.objects.aggregate(
            total_imp=Sum("impressions"),
            total_clk=Sum("clicks"),
            total_rev=Sum("revenue_usd"),
            active_n=Count("id", filter=Q(is_active=True)),
        )
        per_slot = dict(
            AdCampaign.objects.filter(is_active=True).values_list("placement").annotate(c=Count("id"))
        )
        slots = [{**sp, "active_count": per_slot.get(sp["code"], 0)} for sp in PLACEMENT_SPECS]
        imp = agg["total_imp"] or 0
        clk = agg["total_clk"] or 0
        ctx.update({
            "global_cfg": solo,
            "global_form": AdGlobalSettingsForm(instance=solo),
            "slots": slots,
            "ad_types": AdCampaign.AdTypeChoices.choices,
            "kpi_impressions": imp,
            "kpi_clicks": clk,
            "kpi_ctr": round((clk / imp) * 100, 2) if imp else 0.0,
            "kpi_revenue": agg["total_rev"] or 0,
            "kpi_active": agg["active_n"] or 0,
        })
        return ctx


class AdCreateView(DashboardPermissionMixin, AuditedFormMixin, CreateView):
    model = AdCampaign
    form_class = AdCampaignForm
    template_name = "editorial/ad_form.html"
    permission_required = "editorial.add_adcampaign"
    success_url = reverse_lazy("editorial:ads_list")

    def get_initial(self) -> dict[str, Any]:
        initial = super().get_initial()
        pl = (self.request.GET.get("placement") or "").strip()
        if pl:
            initial["placement"] = pl
            match = next((s for s in PLACEMENT_SPECS if s["code"] == pl), None)
            if match:
                initial["dimensions"] = match["dim"]
        return initial

    def get_queryset(self):
        return AdCampaign.objects.select_related("target_league", "media_asset")

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        ctx = super().get_context_data(**kwargs)
        ctx["placement_specs"] = PLACEMENT_SPECS
        obj = getattr(self, "object", None)
        ctx["picked_league"] = (obj.target_league.name_ar or obj.target_league.name) if obj and obj.target_league_id else ""
        ctx["picked_media"] = obj.media_asset.title if obj and obj.media_asset_id else ""
        return ctx

    def form_valid(self, form):
        messages.success(self.request, _("تمت إضافة الحملة الإعلانية بنجاح ✔"))
        return super().form_valid(form)


class AdUpdateView(DashboardPermissionMixin, AuditedFormMixin, UpdateView):
    model = AdCampaign
    form_class = AdCampaignForm
    template_name = "editorial/ad_form.html"
    permission_required = "editorial.change_adcampaign"
    success_url = reverse_lazy("editorial:ads_list")

    def get_queryset(self):
        return AdCampaign.objects.select_related("target_league", "media_asset")

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        ctx = super().get_context_data(**kwargs)
        ctx["placement_specs"] = PLACEMENT_SPECS
        obj = getattr(self, "object", None)
        ctx["picked_league"] = (obj.target_league.name_ar or obj.target_league.name) if obj and obj.target_league_id else ""
        ctx["picked_media"] = obj.media_asset.title if obj and obj.media_asset_id else ""
        return ctx

    def form_valid(self, form):
        messages.success(self.request, _("تم تحديث بيانات الإعلان بنجاح ✔"))
        return super().form_valid(form)


class AdPreviewView(DashboardPermissionMixin, View):
    """Render an isolated iframe preview of an ad (Adsterra / AdSense script or custom banner)."""

    permission_required = "editorial.view_adcampaign"

    def get(self, request: HttpRequest, pk: int) -> HttpResponse:
        ad = get_object_or_404(AdCampaign, pk=pk)
        resp = render(request, "editorial/ad_preview_frame.html", {"ad": ad})
        resp["X-Frame-Options"] = "SAMEORIGIN"
        return resp


class AdToggleView(DashboardPermissionMixin, View):
    permission_required = "editorial.change_adcampaign"

    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        ad = get_object_or_404(AdCampaign, pk=pk)
        toggle_ad_active(ad, user=request.user)
        messages.info(request, _("تم تحديث حالة الإعلان %(name)s.") % {"name": ad.name})
        return redirect("editorial:ads_list")


class AdDeleteView(DashboardPermissionMixin, View):
    permission_required = "editorial.delete_adcampaign"

    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        get_object_or_404(AdCampaign, pk=pk).delete()
        messages.info(request, _("تم حذف الإعلان بنجاح."))
        return redirect("editorial:ads_list")


class AdGlobalSettingsView(DashboardPermissionMixin, View):
    permission_required = "editorial.change_adcampaign"

    def post(self, request: HttpRequest) -> HttpResponse:
        solo = AdGlobalSettings.get_solo()
        if request.POST.get("kill_switch") == "1":
            solo.global_enabled = not solo.global_enabled
            solo.save(update_fields=["global_enabled", "updated_at"])
            state = _("تفعيل") if solo.global_enabled else _("إيقاف")
            messages.warning(request, _("تم %(state)s جميع الإعلانات على مستوى الموقع.") % {"state": state})
            return redirect("editorial:ads_list")
        form = AdGlobalSettingsForm(request.POST, instance=solo)
        if form.is_valid():
            form.save()
            messages.success(request, _("تم حفظ إعدادات الإعلانات وملف ads.txt بنجاح ✔"))
        return redirect("editorial:ads_list")
