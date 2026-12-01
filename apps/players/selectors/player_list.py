"""Read-only selectors for players."""

from typing import Any

from django.db.models import Q, QuerySet

from apps.players.models import Player


def filter_players(params: dict[str, Any]) -> QuerySet[Player]:
    qs = Player.objects.select_related("team").only(
        "id", "name", "name_ar", "position", "position_detail",
        "shirt_number", "nationality", "source", "is_manual",
        "team__id", "team__name", "team__name_ar", "team__colors",
    )
    q = (params.get("q") or "").strip()
    team_id = (params.get("team") or "").strip()
    pos = (params.get("position") or "").strip()
    nat = (params.get("nationality") or "").strip()

    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(name_ar__icontains=q) | Q(team__name__icontains=q) | Q(team__name_ar__icontains=q))
    if team_id.isdigit():
        qs = qs.filter(team_id=int(team_id))
    if pos:
        qs = qs.filter(position=pos)
    if nat:
        qs = qs.filter(nationality__iexact=nat)
    if params.get("injured") == "1":
        qs = qs.filter(Q(injury_status__gt="") | Q(injury_reason__gt=""))
    return qs
