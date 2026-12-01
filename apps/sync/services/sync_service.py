"""Services for resolving PendingMappings and toggling providers/jobs."""

from django.db import transaction

from apps.players.models import Player
from apps.sync.matching.resolver import EXT_FIELD_BY_PROVIDER
from apps.sync.models import PendingMapping, ProviderConfig, SyncJob
from apps.teams.models import Team


@transaction.atomic
def resolve_pending_mapping(pending: PendingMapping, action: str, target_id: int | None = None) -> None:
    """Handle admin action on a PendingMapping: link, create_new, or ignore."""
    if action == "ignore":
        pending.status = PendingMapping.StatusChoices.IGNORED
        pending.save(update_fields=["status", "updated_at"])
        return

    ext_field = EXT_FIELD_BY_PROVIDER.get(pending.provider)
    if action == "link" and target_id and ext_field:
        model_cls = Team if pending.entity_type == "team" else Player
        obj = model_cls.objects.filter(pk=target_id).first()
        if obj:
            if not model_cls.objects.filter(**{ext_field: pending.external_id}).exclude(pk=obj.pk).exists():
                setattr(obj, ext_field, pending.external_id)
                obj.save(update_fields=[ext_field, "updated_at"])
            pending.resolved_to = obj.pk
            pending.status = PendingMapping.StatusChoices.RESOLVED
            pending.save(update_fields=["resolved_to", "status", "updated_at"])
            return

    if action == "create_new" and ext_field:
        name = pending.payload.get("name", f"Entity {pending.external_id}")
        if pending.entity_type == "team":
            obj = Team.objects.filter(**{ext_field: pending.external_id}).first() or Team.objects.create(
                name=name,
                country=pending.payload.get("country", ""),
                short_name=pending.payload.get("short_name", name[:3].upper()),
                source=pending.provider,
                **{ext_field: pending.external_id},
            )
            pending.resolved_to = obj.pk
        elif pending.entity_type == "player":
            team_id = pending.payload.get("team_id")
            team = Team.objects.filter(pk=team_id).first() if team_id else None
            obj = Player.objects.filter(**{ext_field: pending.external_id}).first() or Player.objects.create(
                name=name,
                team=team,
                nationality=pending.payload.get("nationality", ""),
                source=pending.provider,
                **{ext_field: pending.external_id},
            )
            pending.resolved_to = obj.pk
        pending.status = PendingMapping.StatusChoices.RESOLVED
        pending.save(update_fields=["resolved_to", "status", "updated_at"])


@transaction.atomic
def bulk_resolve_pending_mappings(
    ids: list[int] | None,
    action: str,
    apply_all: bool = False,
) -> int:
    """Resolve multiple PendingMappings at once: ignore, create_new, or link_best."""
    qs = PendingMapping.objects.filter(status=PendingMapping.StatusChoices.PENDING)
    if not apply_all:
        if not ids:
            return 0
        qs = qs.filter(pk__in=ids)

    if action == "ignore":
        return qs.update(status=PendingMapping.StatusChoices.IGNORED)

    count = 0
    for pm in qs:
        if action == "link_best":
            cands = pm.candidates or []
            if not cands:
                continue
            resolve_pending_mapping(pm, "link", int(cands[0]["id"]))
            count += 1
        elif action == "create_new":
            resolve_pending_mapping(pm, "create_new")
            count += 1
    return count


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
    from contextlib import suppress
    from datetime import datetime, timedelta

    from django.utils import timezone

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

