"""Centralized quota tracking and rate-limit enforcement across all 5 providers."""

from contextlib import suppress

from django.db import InterfaceError, OperationalError, close_old_connections, connection
from django.db.models import F
from django.utils import timezone

from apps.sync.limits import PROVIDER_LIMITS
from apps.sync.models import ApiUsage


class QuotaExceededError(RuntimeError):
    """Raised before sending a request if the provider quota would be exceeded."""


def _window_key(window_type: str) -> str:
    now = timezone.now()
    if window_type == "day":
        return now.strftime("%Y-%m-%d")
    if window_type == "hour":
        return now.strftime("%Y-%m-%dT%H")
    return now.strftime("%Y-%m-%dT%H:%M")


def get_usage(provider: str, entity: str = "default") -> tuple[int, int, str]:
    cfg = PROVIDER_LIMITS.get(provider, {"limit": 60, "window": "minute"})
    w_type = str(cfg["window"])
    limit = int(cfg["limit"])
    w_key = _window_key(w_type)
    ent = entity if cfg.get("per_entity") else "default"
    usage = ApiUsage.objects.filter(provider=provider, entity=ent, window_key=w_key).first()
    return (usage.count if usage else 0), limit, w_type


def check_quota(provider: str, entity: str = "default", for_lineups: bool = False) -> None:
    used, limit, _ = get_usage(provider, entity)
    cfg = PROVIDER_LIMITS.get(provider, {})
    reserve = int(cfg.get("reserve_for_lineups", 0)) if not for_lineups else 0
    if used >= max(1, limit - reserve):
        raise QuotaExceededError(f"تم بلوغ حد الطلبات للمزوّد {provider} ({used}/{limit})")


def record_usage(provider: str, entity: str = "default") -> int:
    cfg = PROVIDER_LIMITS.get(provider, {"limit": 60, "window": "minute"})
    w_key = _window_key(str(cfg["window"]))
    ent = entity if cfg.get("per_entity") else "default"
    for attempt in range(2):
        try:
            obj, created = ApiUsage.objects.get_or_create(
                provider=provider, entity=ent, window_key=w_key, defaults={"count": 1}
            )
            if not created:
                ApiUsage.objects.filter(pk=obj.pk).update(count=F("count") + 1)
                obj.refresh_from_db(fields=["count"])
            return obj.count
        except (OperationalError, InterfaceError):
            with suppress(Exception):
                connection.close()
                close_old_connections()
            if attempt == 1:
                return 0
    return 0
