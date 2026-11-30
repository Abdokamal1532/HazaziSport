"""Lineup persistence with automatic LineupChange detection."""

from typing import Any

from django.db import transaction
from django.utils import timezone

from apps.matches.models import Lineup, LineupChange, LineupPlayer, Match
from apps.teams.models import Team


@transaction.atomic
def save_lineup(
    match: Match,
    team: Team,
    formation: str,
    coach_name: str,
    players_payload: list[dict[str, Any]],
    is_confirmed: bool = True,
) -> Lineup:
    """Save or update a team lineup and record any formation/starter changes."""
    existing = Lineup.objects.filter(match=match, team=team).prefetch_related("players__player").first()
    old_formation = existing.formation if existing else ""
    old_starters = (
        {lp.player_id: str(lp.player) for lp in existing.players.all() if lp.role == LineupPlayer.RoleChoices.STARTER}
        if existing
        else {}
    )

    lineup, _ = Lineup.objects.update_or_create(
        match=match,
        team=team,
        defaults={
            "formation": formation,
            "coach_name": coach_name,
            "is_confirmed": is_confirmed,
            "fetched_at": timezone.now(),
        },
    )

    if old_formation and formation and old_formation != formation:
        LineupChange.objects.create(
            match=match,
            team=team,
            field=LineupChange.FieldChoices.FORMATION,
            old_value=old_formation,
            new_value=formation,
            minute=match.minute,
        )

    lineup.players.all().delete()
    new_starters: dict[int, str] = {}
    bulk_rows: list[LineupPlayer] = []
    for item in players_payload:
        player = item["player"]
        role = item.get("role", LineupPlayer.RoleChoices.STARTER)
        if role == LineupPlayer.RoleChoices.STARTER:
            new_starters[player.pk] = str(player)
        bulk_rows.append(
            LineupPlayer(
                lineup=lineup,
                player=player,
                shirt_number=item.get("shirt_number"),
                position=item.get("position", ""),
                role=role,
                grid_row=item.get("grid_row"),
                grid_col=item.get("grid_col"),
            )
        )
    LineupPlayer.objects.bulk_create(bulk_rows)

    if old_starters and new_starters:
        removed = set(old_starters) - set(new_starters)
        added = set(new_starters) - set(old_starters)
        for out_id, in_id in zip(removed, added, strict=False):
            LineupChange.objects.create(
                match=match,
                team=team,
                field=LineupChange.FieldChoices.PLAYER,
                old_value=old_starters[out_id],
                new_value=new_starters[in_id],
                minute=match.minute,
            )
    return lineup
