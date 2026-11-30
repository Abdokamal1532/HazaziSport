"""Service helpers to persist API-Football lineups (with grid) and sync subst events into LineupPlayer."""

from typing import Any

from django.utils import timezone

from apps.matches.models import Lineup, LineupChange, LineupPlayer, Match, MatchEvent
from apps.players.models import Player
from apps.sync.mappers import api_football as mapper
from apps.teams.models import Team


def _match_team_for_ext_id(match: Match, ext_id: str) -> Team | None:
    if not ext_id:
        return None
    if match.home_team.api_football_id == ext_id:
        return match.home_team
    if match.away_team.api_football_id == ext_id:
        return match.away_team
    return Team.objects.filter(api_football_id=ext_id).first()


def apply_lineups(match: Match, raw_lineups: list[dict[str, Any]]) -> int:
    """Persist formation, coach, startXI (with grid) & substitutes for a Match inside caller's atomic block."""
    dtos = mapper.map_lineups({"response": raw_lineups}, match.api_football_id or "")
    saved_teams = 0
    for idx, dto in enumerate(dtos):
        team = _match_team_for_ext_id(match, dto.team_external_id)
        if not team:
            team = match.home_team if idx == 0 else match.away_team
        lineup, created = Lineup.objects.get_or_create(
            match=match,
            team=team,
            defaults={
                "formation": dto.formation,
                "coach_name": dto.coach_name,
                "is_confirmed": True,
                "fetched_at": timezone.now(),
            },
        )
        if not created:
            if dto.formation and lineup.formation and dto.formation != lineup.formation:
                LineupChange.objects.create(
                    match=match,
                    team=team,
                    field=LineupChange.FieldChoices.FORMATION,
                    old_value=lineup.formation,
                    new_value=dto.formation,
                )
            lineup.formation = dto.formation or lineup.formation
            lineup.coach_name = dto.coach_name or lineup.coach_name
            lineup.is_confirmed = True
            lineup.fetched_at = timezone.now()
            lineup.save(update_fields=["formation", "coach_name", "is_confirmed", "fetched_at", "updated_at"])

        lineup.players.all().delete()
        existing_players = {
            p.api_football_id: p
            for p in Player.objects.filter(team=team).exclude(api_football_id__isnull=True).exclude(api_football_id="")
            if p.api_football_id
        }
        lp_batch: list[LineupPlayer] = []
        for entry in dto.players:
            p_ext = entry["external_id"]
            p_name = entry["name"] or f"Player {p_ext}"
            p_photo = f"https://media.api-sports.io/football/players/{p_ext}.png" if p_ext else ""
            player = existing_players.get(p_ext) if p_ext else None
            if not player:
                player = Player.objects.filter(team=team, name__iexact=p_name).first()
            if not player:
                player = Player.objects.create(
                    name=p_name,
                    team=team,
                    position=entry["position"][:4] or "MF",
                    shirt_number=entry["shirt_number"],
                    thumb=p_photo,
                    source="api_football",
                    api_football_id=p_ext or None,
                )
                if p_ext:
                    existing_players[p_ext] = player
            elif p_photo and not player.thumb and not player.cutout_url:
                player.thumb = p_photo
                player.save(update_fields=["thumb", "updated_at"])
            lp_batch.append(
                LineupPlayer(
                    lineup=lineup,
                    player=player,
                    shirt_number=entry["shirt_number"],
                    position=(entry["position"] or "")[:8],
                    role=entry["role"],
                    grid_row=entry["grid_row"],
                    grid_col=entry["grid_col"],
                )
            )
        if lp_batch:
            LineupPlayer.objects.bulk_create(lp_batch)
        saved_teams += 1
    return saved_teams


def apply_events_with_subst(match: Match, raw_events: list[dict[str, Any]]) -> int:
    """Persist match events and automatically sync 'subst' events into LineupPlayer subbed_out/in minutes."""
    dtos = mapper.map_events({"response": raw_events}, match.api_football_id or "")
    existing_keys = set(MatchEvent.objects.filter(match=match).values_list("source_event_key", flat=True))
    created = 0
    for dto in dtos:
        team = _match_team_for_ext_id(match, dto.team_external_id) or match.home_team
        p_primary = Player.objects.filter(team=team, name__iexact=dto.player_name).first() if dto.player_name else None
        p_related = (
            Player.objects.filter(team=team, name__iexact=dto.related_player_name).first()
            if dto.related_player_name
            else None
        )
        if dto.source_event_key not in existing_keys:
            MatchEvent.objects.create(
                match=match,
                team=team,
                minute=dto.minute,
                extra_minute=dto.extra_minute,
                type=dto.event_type,
                player=p_primary,
                related_player=p_related,
                detail=dto.detail,
                source_event_key=dto.source_event_key,
            )
            existing_keys.add(dto.source_event_key)
            created += 1

        if dto.event_type == MatchEvent.EventType.SUBST:
            lineup = Lineup.objects.filter(match=match, team=team).first()
            if lineup:
                if dto.player_name:
                    LineupPlayer.objects.filter(
                        lineup=lineup, player__name__iexact=dto.player_name, subbed_out_minute__isnull=True
                    ).update(subbed_out_minute=dto.minute)
                if dto.related_player_name:
                    LineupPlayer.objects.filter(
                        lineup=lineup, player__name__iexact=dto.related_player_name, subbed_in_minute__isnull=True
                    ).update(subbed_in_minute=dto.minute)
                LineupChange.objects.get_or_create(
                    match=match,
                    team=team,
                    field=LineupChange.FieldChoices.PLAYER,
                    old_value=dto.player_name[:160],
                    new_value=dto.related_player_name[:160],
                    minute=dto.minute,
                )
    return created


AF_STAT_LABELS: dict[str, str] = {
    "Ball Possession": "الاستحواذ (%)",
    "Total Shots": "إجمالي التسديدات",
    "Shots on Goal": "التسديدات على المرمى",
    "Corner Kicks": "الركنيات",
    "Fouls": "الأخطاء",
    "Offsides": "التسلل",
    "Yellow Cards": "البطاقات الصفراء",
    "Red Cards": "البطاقات الحمراء",
    "Goalkeeper Saves": "التصديات",
    "Passes %": "دقة التمرير (%)",
}


def apply_api_football_statistics(match: Match, raw_stats: list[dict[str, Any]]) -> bool:
    """Persist API-Football /fixtures/statistics into match.stats."""
    if len(raw_stats) < 2:
        return False
    h_map = {s.get("type"): s.get("value") for s in (raw_stats[0].get("statistics") or [])}
    a_map = {s.get("type"): s.get("value") for s in (raw_stats[1].get("statistics") or [])}
    rows = []
    for key, label in AF_STAT_LABELS.items():
        if key in h_map or key in a_map:
            rows.append({
                "label": label,
                "home": str(h_map.get(key) if h_map.get(key) is not None else 0),
                "away": str(a_map.get(key) if a_map.get(key) is not None else 0),
            })
    if rows:
        match.stats = rows
        match.save(update_fields=["stats", "updated_at"])
        return True
    return False
