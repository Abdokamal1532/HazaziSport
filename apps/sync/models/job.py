"""SyncJob and SyncRun models with Circuit Breaker and plan_restricted status."""

from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.models import TimeStampedModel


class SyncJob(TimeStampedModel):
    key = models.CharField(_("Job Key"), max_length=80, unique=True)
    name_ar = models.CharField(_("Arabic Title"), max_length=160)
    provider = models.CharField(_("Provider"), max_length=32, db_index=True)
    task = models.CharField(_("Task Name"), max_length=80)
    is_enabled = models.BooleanField(_("Enabled"), default=True, db_index=True)
    interval_seconds = models.PositiveIntegerField(_("Interval (seconds)"), default=3600)
    cron_expression = models.CharField(_("Cron Expression"), max_length=64, blank=True)
    params = models.JSONField(_("Parameters"), default=dict, blank=True)
    last_run_at = models.DateTimeField(_("Last Run"), null=True, blank=True)
    next_run_at = models.DateTimeField(_("Next Run"), default=timezone.now, db_index=True)
    consecutive_failures = models.PositiveSmallIntegerField(_("Consecutive Failures"), default=0)

    class Meta:
        ordering = ["provider", "key"]

    def __str__(self) -> str:
        return f"{self.provider}:{self.key}"


class SyncRun(models.Model):
    class StatusChoices(models.TextChoices):
        RUNNING = "running", _("قيد التشغيل")
        SUCCESS = "success", _("ناجح")
        FAILED = "failed", _("فاشل")
        PLAN_RESTRICTED = "plan_restricted", _("غير متاح في الخطة (403)")
        DRY_RUN = "dry_run", _("تشغيل تجريبي")

    job = models.ForeignKey(SyncJob, on_delete=models.CASCADE, related_name="runs")
    started_at = models.DateTimeField(default=timezone.now, db_index=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=24, choices=StatusChoices.choices, default=StatusChoices.RUNNING, db_index=True)
    created_count = models.PositiveIntegerField(default=0)
    updated_count = models.PositiveIntegerField(default=0)
    failed_count = models.PositiveIntegerField(default=0)
    progress_pct = models.PositiveSmallIntegerField(default=0)
    current_step = models.CharField(max_length=200, blank=True)
    error_text = models.TextField(blank=True)
    summary_payload = models.JSONField(default=dict, blank=True)
    raw_error_payload = models.JSONField(null=True, blank=True)

    class Meta:
        ordering = ["-started_at"]

    @property
    def remaining_pct(self) -> int:
        return max(0, 100 - int(self.progress_pct or 0))

    @property
    def duration_seconds(self) -> float | None:
        if not self.finished_at:
            return None
        return round((self.finished_at - self.started_at).total_seconds(), 2)
