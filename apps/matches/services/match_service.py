"""Write services for matches (CRUD, manual field locking, bulk actions)."""

from typing import Any

from django.core.cache import cache
from django.db import transaction

from apps.matches.models import Match


def _invalidate_match_cache(*match_ids: int) -> None:
    keys = [f"portal:match_detail_v2:{mid}" for mid in match_ids if mid]
    if keys:
        cache.delete_many(keys)


@transaction.atomic
def create_match(data: dict[str, Any], user: Any = None) -> Match:
    match = Match(**data)
    match.source = Match.SourceChoices.MANUAL
    match.is_manual = True
    if user and user.is_authenticated:
        match.created_by = user
        match.updated_by = user
    match.save()
    return match


@transaction.atomic
def update_match_manual(match: Match, data: dict[str, Any], user: Any = None) -> Match:
    """Update match fields and lock manually changed fields against automatic sync overwrites."""
    locked = set(match.manual_locked_fields or [])
    for field, value in data.items():
        if hasattr(match, field) and getattr(match, field) != value:
            setattr(match, field, value)
            locked.add(field)
    match.is_manual = True
    match.manual_locked_fields = sorted(locked)
    if user and user.is_authenticated:
        match.updated_by = user
    match.save()
    _invalidate_match_cache(match.pk)
    return match


@transaction.atomic
def unlock_match_for_api(match: Match, user: Any = None) -> Match:
    """Allow automatic API sync to become the source of truth again for this match."""
    match.manual_locked_fields = []
    match.is_manual = False
    if user and user.is_authenticated:
        match.updated_by = user
    match.save(update_fields=["manual_locked_fields", "is_manual", "updated_by", "updated_at"])
    _invalidate_match_cache(match.pk)
    return match


@transaction.atomic
def bulk_action(match_ids: list[int], action: str) -> int:
    qs = Match.objects.filter(pk__in=match_ids)
    if action == "delete":
        count, _ = qs.delete()
        _invalidate_match_cache(*match_ids)
        return count
    if action == "hide":
        affected = qs.update(is_hidden=True)
        _invalidate_match_cache(*match_ids)
        return affected
    if action == "unhide":
        affected = qs.update(is_hidden=False)
        _invalidate_match_cache(*match_ids)
        return affected
    if action == "feature":
        affected = qs.update(is_featured=True)
        _invalidate_match_cache(*match_ids)
        return affected
    return 0
