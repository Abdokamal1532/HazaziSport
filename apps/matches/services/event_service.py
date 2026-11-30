"""Idempotent match event application with automatic substitution tracking."""

from typing import Any

from django.db import transaction

from apps.matches.models import LineupChange, LineupPlayer, Match, MatchEvent


@transaction.atomic
def apply_event(match: Match, payload: dict[str, Any]) -> tuple[MatchEvent, bool]:
    """Insert or update a MatchEvent safely via source_event_key and update LineupPlayer on subst."""
    source_key = payload.get("source_event_key")
    defaults = {
        "match": match,
        "minute": payload["minute"],
        "extra_minute": payload.get("extra_minute"),
        "type": payload["type"],
        "detail": payload.get("detail", ""),
        "team": payload["team"],
        "player": payload.get("player"),
        "related_player": payload.get("related_player"),
    }

    if source_key:
        event, created = MatchEvent.objects.update_or_create(
            source_event_key=source_key, defaults=defaults
        )
    else:
        event = MatchEvent.objects.create(**defaults)
        created = True

    if created and event.type == MatchEvent.EventType.SUBST:
        out_player = event.player
        in_player = event.related_player
        if out_player:
            LineupPlayer.objects.filter(lineup__match=match, player=out_player).update(
                subbed_out_minute=event.minute
            )
        if in_player:
            LineupPlayer.objects.filter(lineup__match=match, player=in_player).update(
                subbed_in_minute=event.minute
            )
        LineupChange.objects.create(
            match=match,
            team=event.team,
            field=LineupChange.FieldChoices.PLAYER,
            old_value=str(out_player) if out_player else "—",
            new_value=str(in_player) if in_player else "—",
            minute=event.minute,
        )

    return event, created
