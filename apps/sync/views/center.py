"""Thin CBVs for the API Sync Center with live progress polling, DB inventory & detailed fetch reports."""

from typing import Any

from django.contrib import messages
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.utils.translation import gettext as _
from django.views import View
from django.views.generic import DetailView, TemplateView

from apps.core.mixins import DashboardPermissionMixin
from apps.leagues.models import League, Standing
from apps.matches.models import Match, MatchEvent
from apps.players.models import Player
from apps.sync.limits import PROVIDER_LIMITS
from apps.sync.models import PendingMapping, ProviderConfig, SyncJob, SyncRun
from apps.sync.priorities import SOURCE_MATRIX_ROWS
from apps.sync.providers import PROVIDER_REGISTRY
from apps.sync.quota import get_usage
from apps.sync.scheduler import start_job_async, test_provider_connection
from apps.sync.services.sync_service import (
    bulk_resolve_pending_mappings,
    cleanup_stale_running_runs,
    resolve_pending_mapping,
    toggle_provider_kill_switch,
    toggle_sync_job,
    wipe_sports_database,
)
from apps.teams.models import Team


def _db_stats() -> dict[str, int]:
    return {
        "leagues": League.objects.count(),
        "teams": Team.objects.count(),
        "players": Player.objects.count(),
        "matches": Match.objects.count(),
        "standings": Standing.objects.count(),
        "events": MatchEvent.objects.count(),
    }


class SyncCenterView(DashboardPermissionMixin, TemplateView):
    template_name = "sync/center.html"
    permission_required = "sync.view_syncjob"

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        cleanup_stale_running_runs()
        ctx = super().get_context_data(**kwargs)
        ctx["tab"] = self.request.GET.get("tab", "providers")
        ctx["db_stats"] = _db_stats()

        jobs_by_provider: dict[str, list[SyncJob]] = {}
        for job in SyncJob.objects.all():
            jobs_by_provider.setdefault(job.provider, []).append(job)

        provider_cards = []
        for cfg in ProviderConfig.objects.all():
            cls = PROVIDER_REGISTRY.get(cfg.provider)
            configured = cls().is_configured if cls else False
            used, limit, window = get_usage(cfg.provider)
            pct = min(100, int((used / max(1, limit)) * 100))
            provider_cards.append({
                "cfg": cfg,
                "configured": configured,
                "used": used,
                "limit": limit,
                "window": window,
                "pct": pct,
                "plan_label": PROVIDER_LIMITS.get(cfg.provider, {}).get("plan_label", ""),
                "jobs": jobs_by_provider.get(cfg.provider, []),
            })

        run_id = self.request.GET.get("run")
        active_run = None
        if run_id and run_id.isdigit():
            active_run = SyncRun.objects.select_related("job").filter(pk=int(run_id)).first()
        if not active_run:
            active_run = SyncRun.objects.select_related("job").first()

        ctx["provider_cards"] = provider_cards
        ctx["active_run"] = active_run
        ctx["jobs"] = SyncJob.objects.all()
        ctx["runs"] = SyncRun.objects.select_related("job")[:30]
        ctx["pending_mappings"] = PendingMapping.objects.filter(status=PendingMapping.StatusChoices.PENDING)
        ctx["source_matrix"] = SOURCE_MATRIX_ROWS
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


class ProviderTestView(DashboardPermissionMixin, View):
    permission_required = "sync.change_syncjob"

    def post(self, request: HttpRequest, provider: str) -> HttpResponse:
        ok, msg = test_provider_connection(provider)
        if ok:
            messages.success(request, f"{provider}: {msg}")
        else:
            messages.error(request, f"{provider}: {msg}")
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
            defaults={"name_ar": self.job_name, "provider": self.job_provider, "task": self.job_task, "interval_seconds": self.job_interval, "is_enabled": True},
        )
        run = start_job_async(job)
        return redirect(f"/dashboard/sync/?tab=providers&run={run.pk}")


class SyncAllNowView(_QuickJobTriggerView):
    job_key, job_name, job_provider, job_task, job_interval = ("full_sync_all", "المزامنة الشاملة لكل البيانات والصور (كل المزوّدين)", "all", "full_sync", 86400)


class EnrichIncompletePlayersView(_QuickJobTriggerView):
    job_key, job_name, job_provider, job_task, job_interval = ("tsdb_enrich_incomplete_players", "🌙 إثراء كل اللاعبين الناقصين من TheSportsDB (صور + بيانات كاملة)", "thesportsdb", "enrich_incomplete_players", 604800)


class SofaScoreBootstrapView(_QuickJobTriggerView):
    job_key, job_name, job_provider, job_task, job_interval = ("sofascore_initial_bootstrap", "جلب شامل لأول مرة (الدوريات + الأندية + كل اللاعبين + الترتيب)", "sofascore", "initial_bootstrap", 86400)


class SofaScoreHistory15YView(_QuickJobTriggerView):
    job_key, job_name, job_provider, job_task, job_interval = ("sofascore_history_15y", "📚 جلب كل المباريات القادمة + أرشيف 15 سنة ماضية (SofaScore)", "sofascore", "history_15y", 604800)


class WipeSportsDataView(DashboardPermissionMixin, View):
    permission_required = "sync.change_syncjob"

    def post(self, request: HttpRequest) -> HttpResponse:
        from django.db import OperationalError

        try:
            wipe_sports_database()
            messages.warning(request, _("تم تفريغ جميع البيانات الرياضية من قاعدة البيانات بنجاح. يمكنك الآن الجلب من الصفر."))
        except OperationalError:
            messages.error(request, _("قاعدة البيانات مشغولة حالياً بمهمة جلب قيد التشغيل — أعد تشغيل السيرفر أو انتظر انتهاء المهمة ثم أعد المحاولة."))
        return redirect("sync:center")


class PendingResolveView(DashboardPermissionMixin, View):
    permission_required = "sync.change_pendingmapping"

    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        pending = get_object_or_404(PendingMapping, pk=pk)
        action = request.POST.get("action", "ignore")
        target = request.POST.get("target_id")
        resolve_pending_mapping(pending, action, int(target) if target and target.isdigit() else None)
        messages.success(request, _("تمت معالجة المطابقة المعلّقة بنجاح."))
        return redirect("/dashboard/sync/?tab=pending")


class PendingBulkResolveView(DashboardPermissionMixin, View):
    permission_required = "sync.change_pendingmapping"

    def post(self, request: HttpRequest) -> HttpResponse:
        action = request.POST.get("action", "ignore")
        apply_all = request.POST.get("apply_all") == "1"
        raw_ids = request.POST.getlist("selected_ids")
        ids = [int(x) for x in raw_ids if x.isdigit()]
        processed = bulk_resolve_pending_mappings(ids=ids, action=action, apply_all=apply_all)
        if processed:
            messages.success(
                request,
                _("تمت معالجة %(n)d مطابقة معلّقة دفعة واحدة بنجاح ✔") % {"n": processed},
            )
        else:
            messages.warning(request, _("يرجى تحديد عنصر واحد على الأقل لتنفيذ الإجراء."))
        return redirect("/dashboard/sync/?tab=pending")
