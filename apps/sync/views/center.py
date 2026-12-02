"""Clean 2-Provider Sync Center CBVs: SofaScore (Local Full Sync) + LiveScore (Scheduled every 60s)."""

from typing import Any

from django.contrib import messages
from django.db import OperationalError
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views import View
from django.views.generic import DetailView, TemplateView

from apps.core.mixins import DashboardPermissionMixin
from apps.sync.limits import PROVIDER_LIMITS
from apps.sync.models import ProviderConfig, SyncJob, SyncRun
from apps.sync.providers import PROVIDER_REGISTRY
from apps.sync.quota import get_usage
from apps.sync.scheduler import start_job_async, test_provider_connection
from apps.sync.services.sync_service import (
    cleanup_stale_running_runs,
    stop_all_running_runs,
    stop_sync_run,
    toggle_provider_kill_switch,
    toggle_sync_job,
    wipe_sports_database,
)

ACTIVE_SYNC_PROVIDERS = ("sofascore", "livescore")


def _db_stats() -> dict[str, int]:
    from django.db import connection

    with connection.cursor() as cur:
        cur.execute(
            "SELECT "
            "(SELECT COUNT(*) FROM leagues_league), "
            "(SELECT COUNT(*) FROM teams_team), "
            "(SELECT COUNT(*) FROM players_player), "
            "(SELECT COUNT(*) FROM matches_match), "
            "(SELECT COUNT(*) FROM leagues_standing), "
            "(SELECT COUNT(*) FROM matches_matchevent)"
        )
        row = cur.fetchone() or (0, 0, 0, 0, 0, 0)
    return {
        "leagues": int(row[0]),
        "teams": int(row[1]),
        "players": int(row[2]),
        "matches": int(row[3]),
        "standings": int(row[4]),
        "events": int(row[5]),
    }


class SyncCenterView(DashboardPermissionMixin, TemplateView):
    template_name = "sync/center.html"
    permission_required = "sync.view_syncjob"

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        cleanup_stale_running_runs()
        ctx = super().get_context_data(**kwargs)
        ctx["tab"] = self.request.GET.get("tab", "providers")
        ctx["db_stats"] = _db_stats()

        ProviderConfig.objects.get_or_create(provider="sofascore", defaults={"display_name": "SofaScore (جلب محلي شامل)", "is_enabled": True})
        ProviderConfig.objects.get_or_create(provider="livescore", defaults={"display_name": "LiveScore (مجدول كل 60 ثانية)", "is_enabled": True})
        SyncJob.objects.get_or_create(
            key="livescore_live_60s",
            defaults={"name_ar": "🔴 تحديث المباريات المباشرة والنتائج والانتهاء (LiveScore كل 60 ثانية)", "provider": "livescore", "task": "live_60s", "interval_seconds": 60, "is_enabled": True},
        )

        jobs_qs = SyncJob.objects.filter(provider__in=ACTIVE_SYNC_PROVIDERS)
        jobs_by_provider: dict[str, list[SyncJob]] = {}
        for job in jobs_qs:
            jobs_by_provider.setdefault(job.provider, []).append(job)

        provider_cards = []
        for cfg in ProviderConfig.objects.filter(provider__in=ACTIVE_SYNC_PROVIDERS):
            cls = PROVIDER_REGISTRY.get(cfg.provider)
            used, limit, window = get_usage(cfg.provider)
            provider_cards.append({
                "cfg": cfg,
                "configured": cls().is_configured if cls else False,
                "used": used,
                "limit": limit,
                "window": window,
                "pct": min(100, int((used / max(1, limit)) * 100)),
                "plan_label": PROVIDER_LIMITS.get(cfg.provider, {}).get("plan_label", ""),
                "jobs": jobs_by_provider.get(cfg.provider, []),
            })

        run_id = self.request.GET.get("run")
        runs_qs = SyncRun.objects.select_related("job").filter(job__provider__in=ACTIVE_SYNC_PROVIDERS)
        active_run = runs_qs.filter(pk=int(run_id)).first() if (run_id and run_id.isdigit()) else runs_qs.first()

        ctx["provider_cards"] = provider_cards
        ctx["active_run"] = active_run
        ctx["jobs"] = jobs_qs
        ctx["runs"] = runs_qs[:30]
        return ctx


class RunProgressPartialView(DashboardPermissionMixin, DetailView):
    """HTML partial polled via fetch() to show live % progress, remaining %, logs & errors."""

    model = SyncRun
    template_name = "sync/partials/run_progress.html"
    context_object_name = "run"
    permission_required = "sync.view_syncjob"

    def get_queryset(self):
        cleanup_stale_running_runs()
        return SyncRun.objects.select_related("job")

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        ctx = super().get_context_data(**kwargs)
        ctx["db_stats"] = _db_stats()
        return ctx


class RunStopView(DashboardPermissionMixin, View):
    permission_required = "sync.change_syncjob"

    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        if stop_sync_run(pk):
            messages.warning(request, _("⏹️ تم إيقاف مهمة الجلب بنجاح."))
        return redirect(f"{reverse('sync:center')}?tab=runs")


class RunStopAllView(DashboardPermissionMixin, View):
    permission_required = "sync.change_syncjob"

    def post(self, request: HttpRequest) -> HttpResponse:
        n = stop_all_running_runs()
        messages.warning(request, _("⛔ تم إيقاف %(n)d مهمة جلب شغالة.") % {"n": n})
        return redirect(f"{reverse('sync:center')}?tab=runs")


class ProviderTestView(DashboardPermissionMixin, View):
    permission_required = "sync.change_syncjob"

    def post(self, request: HttpRequest, provider: str) -> HttpResponse:
        ok, msg = test_provider_connection(provider)
        (messages.success if ok else messages.error)(request, f"{provider}: {msg}")
        return redirect("sync:center")


class ProviderToggleView(DashboardPermissionMixin, View):
    permission_required = "sync.change_syncjob"

    def post(self, request: HttpRequest, provider: str) -> HttpResponse:
        cfg = toggle_provider_kill_switch(provider)
        messages.info(request, _("تم تحديث مفتاح إيقاف المزوّد %(name)s.") % {"name": cfg.display_name})
        return redirect("sync:center")


class JobToggleView(DashboardPermissionMixin, View):
    permission_required = "sync.change_syncjob"

    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        job = toggle_sync_job(pk)
        messages.info(request, _("تم تحديث حالة المهمة %(name)s.") % {"name": job.name_ar})
        return redirect(request.META.get("HTTP_REFERER") or "/dashboard/sync/?tab=jobs")


class JobRunNowView(DashboardPermissionMixin, View):
    permission_required = "sync.change_syncjob"

    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        job = get_object_or_404(SyncJob, pk=pk)
        run = start_job_async(job)
        if run.status == SyncRun.StatusChoices.FAILED and run.error_text:
            messages.error(request, run.error_text)
        return redirect(f"/dashboard/sync/?tab=providers&run={run.pk}")


class _QuickJobTriggerView(DashboardPermissionMixin, View):
    permission_required = "sync.change_syncjob"
    job_key = ""
    job_name = ""
    job_provider = ""
    job_task = ""
    job_interval = 86400

    def post(self, request: HttpRequest) -> HttpResponse:
        job, _ = SyncJob.objects.get_or_create(
            key=self.job_key,
            defaults={
                "name_ar": self.job_name, "provider": self.job_provider,
                "task": self.job_task, "interval_seconds": self.job_interval, "is_enabled": True,
            },
        )
        existing = SyncRun.objects.filter(job=job, status=SyncRun.StatusChoices.RUNNING).order_by("-started_at").first()
        if existing:
            messages.info(request, _("المهمة شغالة بالفعل الآن — يتم عرض التقدم المباشر بدلاً من تشغيل نسخة مكررة لتجنب الحظر."))
            return redirect(f"/dashboard/sync/?tab=providers&run={existing.pk}")
        run = start_job_async(job)
        return redirect(f"/dashboard/sync/?tab=providers&run={run.pk}")


class SofaScoreBootstrapView(_QuickJobTriggerView):
    job_key = "sofascore_initial_bootstrap"
    job_name = "جلب شامل لأول مرة (الدوريات + الأندية + كل اللاعبين + الترتيب)"
    job_provider = "sofascore"
    job_task = "initial_bootstrap"
    job_interval = 86400


class SofaScoreHistory15YView(_QuickJobTriggerView):
    job_key = "sofascore_history_15y"
    job_name = "📚 جلب كل المباريات القادمة + أرشيف 15 سنة ماضية (SofaScore)"
    job_provider = "sofascore"
    job_task = "history_15y"
    job_interval = 604800


class LiveScoreNowView(_QuickJobTriggerView):
    job_key = "livescore_live_60s"
    job_name = "🔴 تحديث المباريات المباشرة والنتائج والانتهاء (LiveScore كل 60 ثانية)"
    job_provider = "livescore"
    job_task = "live_60s"
    job_interval = 60


class WipeSportsDataView(DashboardPermissionMixin, View):
    permission_required = "sync.change_syncjob"

    def post(self, request: HttpRequest) -> HttpResponse:
        try:
            wipe_sports_database()
            messages.warning(request, _("تم تفريغ جميع البيانات الرياضية من قاعدة البيانات بنجاح. يمكنك الآن الجلب من الصفر."))
        except OperationalError:
            messages.error(request, _("قاعدة البيانات مشغولة حالياً بمهمة جلب قيد التشغيل — أعد تشغيل السيرفر أو انتظر انتهاء المهمة."))
        return redirect("sync:center")
