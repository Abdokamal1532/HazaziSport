"""Services for toggling providers/jobs, wiping sports data, and cleaning stale runs."""

from contextlib import suppress
from datetime import datetime, timedelta

from django.db import transaction
from django.utils import timezone

from apps.players.models import Player
from apps.sync.models import PendingMapping, ProviderConfig, SyncJob
from apps.teams.models import Team


@transaction.atomic
def toggle_provider_kill_switch(provider_key: str) -> ProviderConfig:
    cfg = ProviderConfig.objects.get(provider=provider_key)
    cfg.is_enabled = not cfg.is_enabled
    cfg.save(update_fields=["is_enabled", "updated_at"])
    return cfg


@transaction.atomic
def toggle_sync_job(job_id: int) -> SyncJob:
    job = SyncJob.objects.get(pk=job_id)
    job.is_enabled = not job.is_enabled
    if job.is_enabled:
        job.consecutive_failures = 0
    job.save(update_fields=["is_enabled", "consecutive_failures", "updated_at"])
    return job


@transaction.atomic
def wipe_sports_database() -> dict[str, int]:
    """Delete all sports domain records (leagues, teams, players, matches, runs, pending) while keeping users & jobs."""
    from apps.leagues.models import League, Season, Standing
    from apps.matches.models import Lineup, LineupChange, LineupPlayer, Match, MatchEvent
    from apps.sync.models import LeagueProviderMap, SeasonProviderMap, SyncRun
    from apps.teams.models import Venue

    counts = {
        "matches": Match.objects.count(),
        "players": Player.objects.count(),
        "teams": Team.objects.count(),
        "leagues": League.objects.count(),
    }
    MatchEvent.objects.all().delete()
    LineupChange.objects.all().delete()
    LineupPlayer.objects.all().delete()
    Lineup.objects.all().delete()
    Match.objects.all().delete()
    Standing.objects.all().delete()
    Player.objects.all().delete()
    Team.objects.all().delete()
    Venue.objects.all().delete()
    LeagueProviderMap.objects.all().delete()
    SeasonProviderMap.objects.all().delete()
    Season.objects.all().delete()
    League.objects.all().delete()
    PendingMapping.objects.all().delete()
    SyncRun.objects.all().delete()
    return counts


def cleanup_stale_running_runs(stale_minutes: int = 10) -> int:
    """Auto-close a RUNNING SyncRun ONLY if its worker is not active AND had no heartbeat for stale_minutes."""
    from apps.sync.models import SyncRun
    from apps.sync.scheduler import ACTIVE_RUN_IDS

    now = timezone.now()
    cutoff = now - timedelta(minutes=stale_minutes)
    qs = SyncRun.objects.filter(status=SyncRun.StatusChoices.RUNNING).exclude(pk__in=ACTIVE_RUN_IDS)

    closed = 0
    reason = (
        f"توقّفت المهمة تلقائياً بعد مرور {stale_minutes} دقائق بدون أي تقدم جديد "
        "(بسبب إعادة تشغيل الخادم أو انقطاع التشغيل). تم حفظ كل ما تم جلبه ويمكنك استكمال التشغيل."
    )
    for run in qs:
        payload = dict(run.summary_payload or {})
        last_beat = run.started_at
        raw_beat = payload.get("heartbeat_ts")
        if raw_beat:
            with suppress(ValueError):
                last_beat = datetime.fromisoformat(str(raw_beat))
        if last_beat > cutoff:
            continue
        logs = list(payload.get("logs") or [])
        logs.append(f"[{now.strftime('%H:%M:%S')}] ⚠ {reason}")
        payload["logs"] = logs[-50:]
        payload["warning"] = reason
        run.status = SyncRun.StatusChoices.FAILED
        run.finished_at = now
        run.current_step = "توقّفت المهمة (انقطاع التقدم)"
        if not run.error_text:
            run.error_text = reason
        run.summary_payload = payload
        run.save(update_fields=["status", "finished_at", "current_step", "error_text", "summary_payload"])
        closed += 1
    return closed


def stop_sync_run(run_id: int) -> bool:
    """Immediately cancel a single RUNNING SyncRun and signal any live worker thread to abort."""
    from apps.sync.models import SyncRun
    from apps.sync.scheduler import ACTIVE_RUN_IDS, CANCELLED_RUN_IDS

    CANCELLED_RUN_IDS.add(run_id)
    ACTIVE_RUN_IDS.discard(run_id)
    now = timezone.now()
    reason = "⏹️ تم إيقاف المهمة يدوياً بواسطة المدير."
    updated = SyncRun.objects.filter(pk=run_id, status=SyncRun.StatusChoices.RUNNING).update(
        status=SyncRun.StatusChoices.FAILED,
        finished_at=now,
        current_step="تم الإيقاف يدوياً",
        error_text=reason,
    )
    return updated > 0


def stop_all_running_runs() -> int:
    """Immediately cancel ALL currently RUNNING SyncRuns."""
    from apps.sync.models import SyncRun

    ids = list(SyncRun.objects.filter(status=SyncRun.StatusChoices.RUNNING).values_list("id", flat=True))
    return sum(1 for rid in ids if stop_sync_run(rid))
