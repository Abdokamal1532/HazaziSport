"""Apply SofaScore live header, lineups (with Rating), incidents, period stats (xG), and momentum graph."""

import time
from contextlib import suppress
from typing import Any

from django.utils import timezone

from apps.matches.models import Lineup, LineupChange, LineupPlayer, Match, MatchEvent
from apps.players.models import Player
from apps.sync.mappings.positions import map_position
from apps.sync.matching.similarity import name_similarity
from apps.sync.providers.base import ProviderError
from apps.sync.providers.sofascore import SofaScoreProvider
from apps.sync.services.espn_summary import _grid_for_index
from apps.teams.models import Team
from apps.teams.services.squad_enrich import clean_club_name

SOFA_STAT_LABELS: dict[str, str] = {
    "ballPossession": "الاستحواذ (%)", "expectedGoals": "الأهداف المتوقعة (xG)",
    "totalShotsOnGoal": "إجمالي التسديدات", "shotsOnGoal": "التسديدات على المرمى",
    "shotsOffGoal": "التسديدات خارج المرمى", "cornerKicks": "الركنيات", "fouls": "الأخطاء",
    "offsides": "التسلل", "yellowCards": "البطاقات الصفراء", "redCards": "البطاقات الحمراء",
    "goalkeeperSaves": "التصديات", "passes": "التمريرات", "accuratePasses": "التمريرات الدقيقة",
    "bigChanceCreated": "الفرص المحققة",
}


def _match_teams_score(match: Match, ev: dict[str, Any]) -> float:
    h_name, a_name = (ev.get("homeTeam") or {}).get("name") or "", (ev.get("awayTeam") or {}).get("name") or ""
    if not h_name or not a_name:
        return 0.0
    h_sc = max(name_similarity(match.home_team.name, h_name), name_similarity(clean_club_name(match.home_team.name), clean_club_name(h_name)))
    a_sc = max(name_similarity(match.away_team.name, a_name), name_similarity(clean_club_name(match.away_team.name), clean_club_name(a_name)))
    return min(h_sc, a_sc)


def find_sofascore_event_for_match(provider: SofaScoreProvider, match: Match) -> dict[str, Any] | None:
    """Locate the SofaScore event dict matching a DB Match by sofascore_id, live feed, or date."""
    if match.sofascore_id:
        return {"id": match.sofascore_id}
    candidates: list[dict[str, Any]] = []
    with suppress(ProviderError):
        candidates.extend(provider.fetch_live_events().get("events") or [])
    for ev in candidates:
        if _match_teams_score(match, ev) >= 72.0:
            return ev
    sched: list[dict[str, Any]] = []
    with suppress(ProviderError):
        sched = provider.fetch_scheduled_events(match.kickoff_at.strftime("%Y-%m-%d")).get("events") or []
    best, best_sc = None, 0.0
    for ev in sched:
        sc = _match_teams_score(match, ev)
        if sc > best_sc:
            best_sc, best = sc, ev
    return best if best and best_sc >= 72.0 else None


def apply_sofascore_header(match: Match, ev: dict[str, Any]) -> bool:
    """Update sofascore_id, live score, status & minute from a SofaScore event payload."""
    dirty: list[str] = []
    ev_id = str(ev.get("id") or "")
    if ev_id and not match.sofascore_id and not Match.objects.filter(sofascore_id=ev_id).exclude(pk=match.pk).exists():
        match.sofascore_id = ev_id
        dirty.append("sofascore_id")
    st_type, st_desc = ((ev.get("status") or {}).get("type") or "").lower(), ((ev.get("status") or {}).get("description") or "").lower()
    h_score, a_score = (ev.get("homeScore") or {}).get("current"), (ev.get("awayScore") or {}).get("current")
    if st_type == "inprogress":
        new_st = Match.StatusChoices.HALFTIME if ("halftime" in st_desc or "half-time" in st_desc or st_desc == "ht") else Match.StatusChoices.LIVE
        if match.status != new_st:
            match.status = new_st
            dirty.append("status")
        period_ts = (ev.get("time") or {}).get("currentPeriodStartTimestamp")
        if period_ts:
            minute = min(90, max(1, int((time.time() - int(period_ts)) / 60)) + (45 if "2nd" in st_desc else 0))
            if match.minute != minute:
                match.minute = minute
                dirty.append("minute")
    elif st_type == "finished" and match.status != Match.StatusChoices.FINISHED:
        match.status, match.minute = Match.StatusChoices.FINISHED, 90
        dirty.extend(["status", "minute"])
    for attr, val in (("home_score", h_score), ("away_score", a_score)):
        if val is not None and getattr(match, attr) != int(val):
            setattr(match, attr, int(val))
            dirty.append(attr)
    if dirty:
        match.save(update_fields=[*dict.fromkeys(dirty), "updated_at"])
        return True
    return False


def _get_or_create_player(team: Team, p_info: dict[str, Any], shirt: int | None = None) -> Player | None:
    clean = (p_info.get("name") or p_info.get("shortName") or "").strip()[:160]
    if not clean:
        return None
    ext_id, ar = str(p_info.get("id") or ""), ((p_info.get("fieldTranslations") or {}).get("nameTranslation") or {}).get("ar") or ""
    if ext_id and (found := Player.objects.filter(sofascore_id=ext_id).first()):
        return found
    if existing := Player.objects.filter(team=team, name__iexact=clean).first():
        if ext_id and not existing.sofascore_id and not Player.objects.filter(sofascore_id=ext_id).exists():
            existing.sofascore_id = ext_id
            existing.save(update_fields=["sofascore_id", "updated_at"])
        return existing
    use_ext = ext_id if ext_id and not Player.objects.filter(sofascore_id=ext_id).exists() else None
    return Player.objects.create(name=clean, name_ar=ar[:160], team=team, position=map_position(str(p_info.get("position") or "")), shirt_number=shirt, sofascore_id=use_ext, source="sofascore")


def apply_sofascore_lineups(match: Match, raw: dict[str, Any]) -> int:
    """Save home & away formations, starters (with pitch grid & live rating) & substitutes."""
    saved = 0
    for side, team in (("home", match.home_team), ("away", match.away_team)):
        block = raw.get(side) or {}
        players_raw = block.get("players") or []
        if not players_raw:
            continue
        formation = str(block.get("formation") or "")[:24]
        lineup, _ = Lineup.objects.update_or_create(
            match=match, team=team,
            defaults={"formation": formation, "is_confirmed": bool(raw.get("confirmed", True)), "fetched_at": timezone.now()},
        )
        lineup.players.all().delete()
        batch: list[LineupPlayer] = []
        starter_idx = 0
        for item in players_raw:
            p_info = item.get("player") or {}
            jersey = str(item.get("shirtNumber") or item.get("jerseyNumber") or "")
            shirt = int(jersey) if jersey.isdigit() else None
            player = _get_or_create_player(team, p_info, shirt)
            if not player:
                continue
            is_sub = bool(item.get("substitute"))
            row, col = (None, None) if is_sub else _grid_for_index(starter_idx, formation)
            if not is_sub:
                starter_idx += 1
            raw_rating = (item.get("statistics") or {}).get("rating")
            rating = float(raw_rating) if raw_rating is not None else None
            batch.append(LineupPlayer(
                lineup=lineup, player=player,
                role=LineupPlayer.RoleChoices.BENCH if is_sub else LineupPlayer.RoleChoices.STARTER,
                shirt_number=shirt, position=str(item.get("position") or p_info.get("position") or "")[:8],
                grid_row=row, grid_col=col, rating=rating,
            ))
        if batch:
            LineupPlayer.objects.bulk_create(batch, ignore_conflicts=True)
            saved += 1
    if saved:
        match.has_lineups, match.lineups_updated_at = True, timezone.now()
        match.save(update_fields=["has_lineups", "lineups_updated_at", "updated_at"])
    return saved


def apply_sofascore_incidents(match: Match, raw: dict[str, Any]) -> int:
    """Apply goals, assists, cards, VAR & substitutions (syncing subbed_in/out on LineupPlayer)."""
    saved = 0
    for inc in raw.get("incidents") or []:
        itype, minute = (inc.get("incidentType") or "").lower(), int(inc.get("time") or 0)
        if minute <= 0 and itype != "period":
            continue
        team = match.home_team if inc.get("isHome") else match.away_team
        if itype == "goal":
            cls = inc.get("incidentClass") or ""
            ev_type = MatchEvent.EventType.OWN_GOAL if cls == "ownGoal" else (MatchEvent.EventType.PENALTY if cls == "penalty" else MatchEvent.EventType.GOAL)
            MatchEvent.objects.get_or_create(
                match=match, team=team, minute=minute, type=ev_type, player=_get_or_create_player(team, inc.get("player") or {}),
                defaults={"related_player": _get_or_create_player(team, inc.get("assist1") or {}), "detail": str(cls or "Goal")[:160]},
            )
            saved += 1
        elif itype == "card":
            cls = (inc.get("incidentClass") or "").lower()
            MatchEvent.objects.get_or_create(
                match=match, team=team, minute=minute,
                type=MatchEvent.EventType.RED if "red" in cls else MatchEvent.EventType.YELLOW,
                player=_get_or_create_player(team, inc.get("player") or {}),
                defaults={"detail": str(inc.get("reason") or cls)[:160]},
            )
            saved += 1
        elif itype == "substitution":
            out_info, in_info = inc.get("playerOut") or {}, inc.get("playerIn") or {}
            out_p, in_p = _get_or_create_player(team, out_info), _get_or_create_player(team, in_info)
            out_n, in_n = out_info.get("name") or "", in_info.get("name") or ""
            MatchEvent.objects.get_or_create(
                match=match, team=team, minute=minute, type=MatchEvent.EventType.SUBST, player=out_p,
                defaults={"related_player": in_p, "detail": f"تبديل: خروج {out_n} · دخول {in_n}"[:160]},
            )
            if out_p:
                LineupPlayer.objects.filter(lineup__match=match, lineup__team=team, player=out_p).update(subbed_out_minute=minute)
            if in_p:
                LineupPlayer.objects.filter(lineup__match=match, lineup__team=team, player=in_p).update(subbed_in_minute=minute)
            LineupChange.objects.get_or_create(
                match=match, team=team, field=LineupChange.FieldChoices.PLAYER, minute=minute,
                defaults={"old_value": out_n[:160], "new_value": in_n[:160]},
            )
            saved += 1
        elif itype == "vardecision":
            MatchEvent.objects.get_or_create(
                match=match, team=team, minute=minute, type=MatchEvent.EventType.VAR,
                player=_get_or_create_player(team, inc.get("player") or {}),
                defaults={"detail": str(inc.get("incidentClass") or "VAR")[:160]},
            )
            saved += 1
    return saved


def apply_sofascore_statistics(match: Match, raw: dict[str, Any]) -> int:
    """Apply ALL + per-period (1ST/2ND) statistics including xG, passes & big chances."""
    periods = raw.get("statistics") or []
    if not periods:
        return 0
    by_period: dict[str, list[dict[str, str]]] = {}
    for p in periods:
        p_name = str(p.get("period") or "ALL")
        rows = [
            {"label": SOFA_STAT_LABELS[item["key"]], "home": str(item.get("home") or "0"), "away": str(item.get("away") or "0")}
            for grp in p.get("groups") or []
            for item in grp.get("statisticsItems") or []
            if item.get("key") in SOFA_STAT_LABELS
        ]
        if rows:
            by_period[p_name] = rows
    if by_period:
        match.stats = by_period.get("ALL") or next(iter(by_period.values()))
        match.period_stats = by_period
        match.save(update_fields=["stats", "period_stats", "updated_at"])
        return 1
    return 0


def sync_match_from_sofascore(match: Match, event: dict[str, Any] | None = None, include_lineups: bool = True) -> dict[str, int]:
    """Fetch & apply SofaScore header, optional lineups, incidents, stats & momentum graph."""
    provider = SofaScoreProvider()
    ev = event or find_sofascore_event_for_match(provider, match)
    if not ev or not ev.get("id"):
        return {"score": 0, "lineups": 0, "events": 0, "stats": 0, "graph": 0}
    ev_id = ev["id"]
    res = {"score": 1 if apply_sofascore_header(match, ev) else 0, "lineups": 0, "events": 0, "stats": 0, "graph": 0}
    tasks: list[tuple[str, Any, Any]] = [("events", provider.fetch_incidents, apply_sofascore_incidents), ("stats", provider.fetch_statistics, apply_sofascore_statistics)]
    if include_lineups:
        tasks.insert(0, ("lineups", provider.fetch_lineups, apply_sofascore_lineups))
    for key, fn, applier in tasks:
        with suppress(ProviderError):
            payload = fn(ev_id)
            if payload:
                res[key] = applier(match, payload)
    with suppress(ProviderError):
        graph = provider.fetch_graph(ev_id)
        if graph and graph.get("graphPoints"):
            match.momentum_graph = graph
            match.save(update_fields=["momentum_graph", "updated_at"])
            res["graph"] = 1
    return res
