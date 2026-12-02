"""Task runner & scheduler with live progress tracking, async thread execution, Kill Switch & Circuit Breaker."""

import sys
import threading
import traceback
from datetime import timedelta

from django.db import close_old_connections
from django.utils import timezone

from apps.sync.limits import CIRCUIT_BREAKER_THRESHOLD
from apps.sync.models import ProviderConfig, ProviderCoverage, SyncJob, SyncRun
from apps.sync.providers import PROVIDER_REGISTRY, ProviderError
from apps.sync.tasks import TASK_REGISTRY

ACTIVE_RUN_IDS: set[int] = set()
CANCELLED_RUN_IDS: set[int] = set()


def test_provider_connection(provider_key: str) -> tuple[bool, str]:
    """Run provider healthcheck and persist Sportmonks plan coverage if discovered."""
    provider_cls = PROVIDER_REGISTRY.get(provider_key)
    if not provider_cls:
        return False, "مزوّد غير معروف"
    cfg, _ = ProviderConfig.objects.get_or_create(
        provider=provider_key, defaults={"display_name": provider_key}
    )
    provider = provider_cls()
    if not provider.is_configured:
        cfg.last_health_ok = False
        cfg.last_health_message = "مفتاح غير صالح أو مفقود في .env"
        cfg.last_checked_at = timezone.now()
        cfg.save()
        return False, cfg.last_health_message

    try:
        ok, msg, coverage = provider.healthcheck()
        cfg.last_health_ok = ok
        cfg.last_health_message = msg
        cfg.last_checked_at = timezone.now()
        if coverage:
            cfg.coverage_leagues = coverage
            for item in coverage:
                ProviderCoverage.objects.update_or_create(
                    provider=provider_key,
                    external_league_id=item["external_league_id"],
                    defaults={"league_name": item["league_name"], "country": item["country"]},
                )
        cfg.save()
        return ok, msg
    except ProviderError as exc:
        cfg.last_health_ok = False
        cfg.last_health_message = exc.ui_message
        cfg.last_checked_at = timezone.now()
        cfg.save()
        return False, exc.ui_message


def _run_job_into_run(job: SyncJob, run: SyncRun, dry_run: bool = False) -> SyncRun:
    """Execute a SyncJob while streaming live progress_pct, current_step & logs into SyncRun."""
    logs: list[str] = [f"[{timezone.now().strftime('%H:%M:%S')}] بدء المهمة: {job.name_ar} ({job.provider})"]

    def _on_progress(pct: int, step: str, log_line: str = "", created: int | None = None, updated: int | None = None) -> None:
        if run.pk in CANCELLED_RUN_IDS:
            raise RuntimeError("⏹️ تم إيقاف المهمة يدوياً بواسطة المدير.")
        clamped = max(1, min(99, int(pct)))
        if log_line:
            logs.append(f"[{timezone.now().strftime('%H:%M:%S')}] {log_line}")
        update_data: dict[str, object] = {
            "progress_pct": clamped,
            "current_step": step[:195],
            "summary_payload": {
                "description": step,
                "heartbeat_ts": timezone.now().isoformat(),
                "logs": logs[-40:],
                "samples": [],
            },
        }
        if created is not None:
            update_data["created_count"] = int(created)
        if updated is not None:
            update_data["updated_count"] = int(updated)
        SyncRun.objects.filter(pk=run.pk).update(**update_data)

    provider_cls = PROVIDER_REGISTRY.get(job.provider)
    if job.provider != "all" and (not provider_cls or not provider_cls().is_configured):
        run.status = SyncRun.StatusChoices.FAILED
        run.progress_pct = 100
        run.current_step = "فشل: مفتاح API مفقود أو غير صالح"
        run.error_text = f"[{job.provider}] مفتاح API غير صالح أو مفقود في ملف .env"
        run.summary_payload = {"description": run.error_text, "logs": logs, "samples": []}
        run.finished_at = timezone.now()
        run.save()
        return run

    try:
        if dry_run:
            run.status = SyncRun.StatusChoices.DRY_RUN
            run.progress_pct = 100
            run.current_step = "اكتمل التشغيل التجريبي بنجاح"
            run.summary_payload = {
                "description": f"تشغيل تجريبي ناجح للمهمة {job.name_ar} دون تعديل القاعدة.",
                "logs": logs,
                "samples": [],
            }
            run.finished_at = timezone.now()
            run.save()
            return run

        task_fn = TASK_REGISTRY.get((job.provider, job.task))
        if task_fn:
            _on_progress(5, f"جاري الاتصال بمزوّد {job.provider}...", f"إرسال الطلب إلى {job.provider}")
            res = task_fn(job.params, on_progress=_on_progress)
            created_n = int(res.get("created", 0))
            updated_n = int(res.get("updated", 0))
            pending_n = int(res.get("pending", 0))
            desc = res.get("description", "")
            logs.append(f"[{timezone.now().strftime('%H:%M:%S')}] ✔ اكتمل الجلب: +{created_n} جديد، ↻ {updated_n} محدَّث.")
            warning_msg = ""
            if created_n == 0 and updated_n == 0:
                warning_msg = (
                    "اكتمل الاتصال بالمزوّد بنجاح، ولكن لم تُرجع نقطة النهاية أي سجلات جديدة أو محدّثة "
                    "(تحقق من تغطية الخطة أو وجود بيانات لهذا الدوري/التاريخ)."
                )
            run.status = SyncRun.StatusChoices.SUCCESS
            run.progress_pct = 100
            run.current_step = "اكتملت عملية الجلب بنجاح (100%)"
            run.created_count = created_n
            run.updated_count = updated_n
            run.summary_payload = {
                "description": desc,
                "warning": warning_msg,
                "pending": pending_n,
                "logs": logs[-50:],
                "samples": res.get("samples", []),
            }
            job.consecutive_failures = 0
        else:
            _on_progress(30, f"جاري فحص الاتصال مع {job.provider}...", "اختبار Healthcheck")
            ok, msg, _ = provider_cls().healthcheck()
            run.status = SyncRun.StatusChoices.SUCCESS if ok else SyncRun.StatusChoices.FAILED
            run.progress_pct = 100
            run.current_step = "اكتمل فحص الاتصال" if ok else "فشل فحص الاتصال"
            if not ok:
                run.error_text = msg
            logs.append(f"[{timezone.now().strftime('%H:%M:%S')}] {msg}")
            run.summary_payload = {"description": msg, "logs": logs[-50:], "samples": []}
            job.consecutive_failures = 0 if ok else job.consecutive_failures + 1
    except ProviderError as exc:
        print(f"\n[SYNC ERROR][{job.provider}:{job.task}] {exc.code}: {exc.ui_message} | {exc.detail}", file=sys.stderr, flush=True)
        run.failed_count = 1
        run.progress_pct = 100
        run.current_step = f"توقّف بسبب خطأ من المزوّد ({exc.code})"
        run.error_text = f"[{job.provider}] {exc.ui_message} — التفاصيل: {exc.detail}"
        logs.append(f"[{timezone.now().strftime('%H:%M:%S')}] ❌ خطأ: {run.error_text}")
        run.summary_payload = {"description": run.error_text, "logs": logs[-50:], "samples": []}
        if exc.code == "plan_restricted":
            run.status = SyncRun.StatusChoices.PLAN_RESTRICTED
            job.is_enabled = False
        else:
            run.status = SyncRun.StatusChoices.FAILED
            job.consecutive_failures += 1
            if job.consecutive_failures >= CIRCUIT_BREAKER_THRESHOLD:
                job.is_enabled = False
                run.error_text += " · تم إيقاف المهمة تلقائياً عبر قاطع الدائرة (5 إخفاقات)."
    except Exception as exc:
        print(f"\n[SYNC EXCEPTION][{job.provider}:{job.task}] {type(exc).__name__}: {exc}\n{traceback.format_exc()}", file=sys.stderr, flush=True)
        run.failed_count = 1
        run.progress_pct = 100
        run.status = SyncRun.StatusChoices.FAILED
        run.current_step = "فشل غير متوقع أثناء الجلب أو الحفظ"
        run.error_text = f"[{job.provider}] فشل تحويل/حفظ البيانات: {type(exc).__name__}: {exc}"
        logs.append(f"[{timezone.now().strftime('%H:%M:%S')}] ❌ استثناء: {run.error_text}")
        run.summary_payload = {"description": run.error_text, "logs": logs[-50:], "samples": []}
        job.consecutive_failures += 1

    now = timezone.now()
    run.finished_at = now
    run.save()
    job.last_run_at = now
    job.next_run_at = now + timedelta(seconds=job.interval_seconds)
    job.save(update_fields=["last_run_at", "next_run_at", "consecutive_failures", "is_enabled", "updated_at"])
    return run


def _create_initial_run(job: SyncJob, dry_run: bool = False) -> tuple[SyncRun, bool]:
    """Create a SyncRun or immediately fail if Kill Switch is off. Returns (run, should_execute)."""
    prov_cfg = ProviderConfig.objects.filter(provider=job.provider).first()
    if prov_cfg and not prov_cfg.is_enabled:
        err = f"المزوّد {job.provider} متوقف حالياً عبر مفتاح الإيقاف (Kill Switch). فعّله أولاً."
        run = SyncRun.objects.create(
            job=job,
            finished_at=timezone.now(),
            status=SyncRun.StatusChoices.FAILED,
            progress_pct=100,
            current_step="تم الإلغاء: المزوّد متوقف",
            error_text=err,
            summary_payload={"description": err, "logs": [f"❌ {err}"], "samples": []},
        )
        return run, False

    run = SyncRun.objects.create(
        job=job,
        status=SyncRun.StatusChoices.DRY_RUN if dry_run else SyncRun.StatusChoices.RUNNING,
        progress_pct=5,
        current_step=f"جاري تهيئة الاتصال بمزوّد {job.provider}...",
        summary_payload={
            "description": f"بدء تشغيل {job.name_ar}...",
            "logs": [f"[{timezone.now().strftime('%H:%M:%S')}] جاري تشغيل {job.name_ar}..."],
            "samples": [],
        },
    )
    return run, True


def execute_job(job: SyncJob, dry_run: bool = False) -> SyncRun:
    """Execute a SyncJob synchronously (used by management commands and tests)."""
    run, should_run = _create_initial_run(job, dry_run=dry_run)
    if not should_run:
        return run
    return _run_job_into_run(job, run, dry_run=dry_run)


def start_job_async(job: SyncJob) -> SyncRun:
    """Create a running SyncRun and execute the job in a background thread for live UI polling."""
    run, should_run = _create_initial_run(job, dry_run=False)
    if not should_run:
        return run

    ACTIVE_RUN_IDS.add(run.pk)

    def _worker() -> None:
        close_old_connections()
        try:
            fresh_job = SyncJob.objects.get(pk=job.pk)
            fresh_run = SyncRun.objects.get(pk=run.pk)
            _run_job_into_run(fresh_job, fresh_run, dry_run=False)
        finally:
            ACTIVE_RUN_IDS.discard(run.pk)
            close_old_connections()

    thread = threading.Thread(target=_worker, name=f"sync-run-{run.pk}", daemon=True)
    thread.start()
    return run


def run_due_jobs(dry_run: bool = False) -> list[SyncRun]:
    due = SyncJob.objects.filter(is_enabled=True, next_run_at__lte=timezone.now())
    return [execute_job(job, dry_run=dry_run) for job in due]
