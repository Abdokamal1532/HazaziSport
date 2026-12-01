"""Apply ESPN Public /summary payload: venue, referee, rosters/lineups, keyEvents (with subst) & boxscore stats."""

from typing import Any

from django.utils import timezone

from apps.matches.models import Lineup, LineupChange, LineupPlayer, Match, MatchEvent
from apps.players.models import Player
from apps.sync.mappings.positions import map_event_type, map_position
from apps.teams.models import Team, Venue

ESPN_STAT_LABELS: dict[str, str] = {
    "possessionPct": "الاستحواذ (%)",
    "totalShots": "إجمالي التسديدات",
    "shotsOnTarget": "التسديدات على المرمى",
    "wonCorners": "الركنيات",
    "foulsCommitted": "الأخطاء",
    "offsides": "التسلل",
    "yellowCards": "البطاقات الصفراء",
    "redCards": "البطاقات الحمراء",
    "saves": "التصديات",
}


def _team_for_espn(match: Match, team_obj: dict[str, Any], home_away: str = "") -> Team:
    ext_id = str(team_obj.get("id") or "")
    if home_away == "home" or (ext_id and match.home_team.espn_id == ext_id):
        return match.home_team
    if home_away == "away" or (ext_id and match.away_team.espn_id == ext_id):
        return match.away_team
    return match.home_team


def _grid_for_index(idx: int, formation: str) -> tuple[int, int]:
    """Compute (row, col) on pitch from starter index (0=GK) and formation like '4-3-3'."""
    if idx == 0:
        return 1, 3
    lines = [int(x) for x in (formation or "4-4-2").split("-") if x.isdigit()]
    if not lines:
        lines = [4, 4, 2]
    rem = idx - 1
    for line_idx, count in enumerate(lines, start=2):
        if rem < count:
            col = max(1, min(5, round(((rem + 0.5) / max(1, count)) * 5)))
            return min(5, line_idx), col
        rem -= count
    return 4, 3


def _apply_venue_and_referee(match: Match, raw: dict[str, Any]) -> None:
    game_info = raw.get("gameInfo") or {}
    dirty: list[str] = []
    venue_name = (game_info.get("venue") or {}).get("fullName") or ""
    if venue_name and not match.venue_id:
        venue, _ = Venue.objects.get_or_create(name=venue_name[:160])
        match.venue = venue
        dirty.append("venue")
    officials = game_info.get("officials") or []
    ref_name = (officials[0].get("displayName") or "") if officials else ""
    if ref_name and not match.referee:
        match.referee = ref_name[:140]
        dirty.append("referee")
    if dirty:
        dirty.append("updated_at")
        match.save(update_fields=dirty)


def _apply_espn_rosters(match: Match, raw: dict[str, Any]) -> int:
    rosters = raw.get("rosters") or []
    saved = 0
    for roster in rosters:
        team = _team_for_espn(match, roster.get("team") or {}, roster.get("homeAway", ""))
        formation = str(roster.get("formation") or "")[:24]
        entries = roster.get("roster") or []
        if not entries:
            continue
        lineup, _ = Lineup.objects.update_or_create(
            match=match,
            team=team,
            defaults={"formation": formation, "is_confirmed": True, "fetched_at": timezone.now()},
        )
        lineup.players.all().delete()
        existing_p = {
            p.espn_id: p
            for p in Player.objects.filter(team=team).exclude(espn_id__isnull=True).exclude(espn_id="")
            if p.espn_id
        }
        lp_batch: list[LineupPlayer] = []
        starter_idx = 0
        for item in entries:
            ath = item.get("athlete") or {}
            p_ext = str(ath.get("id") or "")
            p_name = ath.get("displayName") or ath.get("fullName") or ""
            if not p_name:
                continue
            pos_raw = (item.get("position") or {}).get("abbreviation") or ""
            jersey_raw = str(item.get("jersey") or "")
            shirt = int(jersey_raw) if jersey_raw.isdigit() else None
            player = existing_p.get(p_ext) if p_ext else None
            if not player:
                player = Player.objects.filter(team=team, name__iexact=p_name).first()
            if not player:
                player = Player.objects.create(
                    name=p_name[:160],
                    team=team,
                    position=map_position(pos_raw),
                    shirt_number=shirt,
                    source="espn",
                    espn_id=p_ext or None,
                )
                if p_ext:
                    existing_p[p_ext] = player
            is_starter = bool(item.get("starter"))
            row, col = _grid_for_index(starter_idx, formation) if is_starter else (None, None)
            if is_starter:
                starter_idx += 1
            lp_batch.append(
                LineupPlayer(
                    lineup=lineup,
                    player=player,
                    shirt_number=shirt,
                    position=pos_raw[:8],
                    role=LineupPlayer.RoleChoices.STARTER if is_starter else LineupPlayer.RoleChoices.BENCH,
                    grid_row=row,
                    grid_col=col,
                )
            )
        if lp_batch:
            LineupPlayer.objects.bulk_create(lp_batch)
            saved += 1
    if saved:
        match.has_lineups = True
        match.lineups_updated_at = timezone.now()
        match.save(update_fields=["has_lineups", "lineups_updated_at", "updated_at"])
    return saved


def _apply_espn_events(match: Match, raw: dict[str, Any]) -> int:
    key_events = raw.get("keyEvents") or []
    existing_keys = set(MatchEvent.objects.filter(match=match).values_list("source_event_key", flat=True))
    created = 0
    for idx, ev in enumerate(key_events):
        clock = str((ev.get("clock") or {}).get("displayValue") or "0").replace("'", "")
        base_min = clock.split("+")[0]
        minute = int(base_min) if base_min.isdigit() else 0
        extra = int(clock.split("+")[1]) if "+" in clock and clock.split("+")[1].isdigit() else None
        raw_type = (ev.get("type") or {}).get("text") or (ev.get("type") or {}).get("type") or ""
        ev_text = ev.get("text") or ""
        etype = map_event_type(raw_type or ev_text)
        detail_txt = ev_text if ev_text else raw_type
        if raw_type and ev_text and raw_type.lower() not in ev_text.lower():
            detail_txt = f"{raw_type}: {ev_text}"
        team = _team_for_espn(match, ev.get("team") or {})
        parts = ev.get("participants") or []
        p1_name = ((parts[0].get("athlete") or {}).get("displayName") or "") if parts else ""
        p2_name = ((parts[1].get("athlete") or {}).get("displayName") or "") if len(parts) > 1 else ""
        ev_key = f"espn:{match.espn_id}:{ev.get('id') or idx}"
        if ev_key not in existing_keys:
            p1 = Player.objects.filter(team=team, name__iexact=p1_name).first() if p1_name else None
            p2 = Player.objects.filter(team=team, name__iexact=p2_name).first() if p2_name else None
            MatchEvent.objects.create(
                match=match,
                team=team,
                minute=minute,
                extra_minute=extra,
                type=etype,
                player=p1,
                related_player=p2,
                detail=detail_txt[:200],
                source_event_key=ev_key,
            )
            existing_keys.add(ev_key)
            created += 1
        if etype == MatchEvent.EventType.SUBST:
            lineup = Lineup.objects.filter(match=match, team=team).first()
            if lineup:
                if p1_name:
                    LineupPlayer.objects.filter(
                        lineup=lineup, player__name__iexact=p1_name, subbed_out_minute__isnull=True
                    ).update(subbed_out_minute=minute)
                if p2_name:
                    LineupPlayer.objects.filter(
                        lineup=lineup, player__name__iexact=p2_name, subbed_in_minute__isnull=True
                    ).update(subbed_in_minute=minute)
                LineupChange.objects.get_or_create(
                    match=match, team=team, field=LineupChange.FieldChoices.PLAYER,
                    old_value=p1_name[:160], new_value=p2_name[:160], minute=minute,
                )
    return created


def _apply_espn_stats(match: Match, raw: dict[str, Any]) -> bool:
    teams_box = (raw.get("boxscore") or {}).get("teams") or []
    if len(teams_box) < 2:
        return False
    home_stats = {s.get("name"): s.get("displayValue") for s in (teams_box[0].get("statistics") or [])}
    away_stats = {s.get("name"): s.get("displayValue") for s in (teams_box[1].get("statistics") or [])}
    rows = []
    for key, label in ESPN_STAT_LABELS.items():
        if key in home_stats or key in away_stats:
            rows.append({"label": label, "home": str(home_stats.get(key) or "0"), "away": str(away_stats.get(key) or "0")})
    if rows:
        match.stats = rows
        match.save(update_fields=["stats", "updated_at"])
        return True
    return False


def apply_espn_summary(match: Match, raw: dict[str, Any]) -> dict[str, int]:
    """Apply full ESPN summary payload (venue, referee, lineups, events, stats) inside caller's atomic block."""
    _apply_venue_and_referee(match, raw)
    lineups_n = _apply_espn_rosters(match, raw)
    events_n = _apply_espn_events(match, raw)
    stats_ok = 1 if _apply_espn_stats(match, raw) else 0
    return {"lineups": lineups_n, "events": events_n, "stats": stats_ok}
