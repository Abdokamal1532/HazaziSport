"""Apply SofaScore live header, lineups (with Rating), incidents, period stats (xG), and momentum graph."""

import time
from contextlib import suppress
from typing import Any

from django.utils import timezone

from apps.matches.models import Lineup, LineupPlayer, Match
from apps.sync.matching.similarity import name_similarity
from apps.sync.providers.base import ProviderError
from apps.sync.providers.sofascore import SofaScoreProvider
from apps.sync.services.sofascore_incidents import (
    apply_sofascore_incidents,
    get_or_create_sofa_player,
)
from apps.teams.services.squad_enrich import clean_club_name

_COL_SLOTS: dict[int, tuple[int, ...]] = {
    1: (3,),
    2: (2, 4),
    3: (1, 3, 5),
    4: (1, 2, 4, 5),
    5: (1, 2, 3, 4, 5),
}


def _grid_for_index(idx: int, formation: str) -> tuple[int, int]:
    """Map 0-based starter index to unique (row, col) on a 5-row pitch grid (no banker-rounding overlap)."""
    if idx == 0:
        return 1, 3
    lines, cursor = [int(x) for x in formation.split("-") if x.isdigit()] or [4, 3, 3], 1
    for row_i, count in enumerate(lines, start=2):
        if idx < cursor + count:
            pos_i = idx - cursor
            slots = _COL_SLOTS.get(count)
            col = slots[pos_i] if slots and pos_i < len(slots) else max(1, min(5, pos_i + 1))
            return min(5, row_i), col
        cursor += count
    return 5, 3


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
    """Locate the FULL SofaScore event dict (with status, score & time) by sofascore_id, live feed, or date."""
    if match.sofascore_id:
        with suppress(ProviderError):
            ev = (provider.fetch_event(match.sofascore_id) or {}).get("event")
            if isinstance(ev, dict) and ev.get("id"):
                return ev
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
    scored = [(_match_teams_score(match, ev), ev) for ev in sched]
    best_sc, best = max(scored, key=lambda pair: pair[0], default=(0.0, None))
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
        if new_st == Match.StatusChoices.HALFTIME:
            if match.clock_display != "HT":
                match.clock_display = "HT"
                dirty.append("clock_display")
        elif "penalt" in st_desc:
            ph, pa = (ev.get("homeScore") or {}).get("penalties"), (ev.get("awayScore") or {}).get("penalties")
            clk = f"PEN|{ph}-{pa}" if ph is not None and pa is not None else "PEN"
            if match.clock_display != clk:
                match.clock_display = clk
                dirty.append("clock_display")
        elif period_ts:
            offset = 90 if "extra" in st_desc else (45 if "2nd" in st_desc else 0)
            elapsed = max(1, int((time.time() - int(period_ts)) / 60))
            base_cap = 45 if offset == 0 else (90 if offset == 45 else 120)
            raw_min = offset + elapsed
            if raw_min > base_cap:
                clk = f"{base_cap}+{raw_min - base_cap}'"
                minute = base_cap
            else:
                clk = f"{raw_min}'"
                minute = raw_min
            if match.minute != minute:
                match.minute = minute
                dirty.append("minute")
            if match.clock_display != clk:
                match.clock_display = clk
                dirty.append("clock_display")
    elif st_type == "finished":
        ph, pa = (ev.get("homeScore") or {}).get("penalties"), (ev.get("awayScore") or {}).get("penalties")
        if "penalt" in st_desc or (ph is not None and pa is not None):
            clk = f"AP|{ph}-{pa}" if ph is not None and pa is not None else "AP"
        elif "extra" in st_desc:
            clk = "AET"
        else:
            clk = "FT"
        if match.status != Match.StatusChoices.FINISHED:
            match.status, match.minute = Match.StatusChoices.FINISHED, 90
            dirty.extend(["status", "minute"])
        if match.clock_display != clk:
            match.clock_display = clk
            dirty.append("clock_display")
    for attr, val in (("home_score", h_score), ("away_score", a_score)):
        if val is not None and getattr(match, attr) != int(val):
            setattr(match, attr, int(val))
            dirty.append(attr)
    if not dirty:
        return False
    match.save(update_fields=[*dict.fromkeys(dirty), "updated_at"])
    return True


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
        batch, starter_idx = [], 0
        for item in players_raw:
            p_info = item.get("player") or {}
            jersey = str(item.get("shirtNumber") or item.get("jerseyNumber") or "")
            shirt = int(jersey) if jersey.isdigit() else None
            if not (player := get_or_create_sofa_player(team, p_info, shirt)):
                continue
            is_sub = bool(item.get("substitute"))
            row, col = (None, None) if is_sub else _grid_for_index(starter_idx, formation)
            starter_idx += 0 if is_sub else 1
            raw_rating = (item.get("statistics") or {}).get("rating")
            batch.append(LineupPlayer(
                lineup=lineup, player=player,
                role=LineupPlayer.RoleChoices.BENCH if is_sub else LineupPlayer.RoleChoices.STARTER,
                shirt_number=shirt, position=str(item.get("position") or p_info.get("position") or "")[:8],
                grid_row=row, grid_col=col, rating=float(raw_rating) if raw_rating is not None else None,
            ))
        if batch:
            LineupPlayer.objects.bulk_create(batch, ignore_conflicts=True)
            saved += 1
    if saved:
        match.has_lineups, match.lineups_updated_at = True, timezone.now()
        match.save(update_fields=["has_lineups", "lineups_updated_at", "updated_at"])
    return saved


def apply_sofascore_statistics(match: Match, raw: dict[str, Any]) -> int:
    """Apply ALL + per-period (1ST/2ND) statistics including xG, passes & big chances."""
    by_period: dict[str, list[dict[str, str]]] = {}
    for p in raw.get("statistics") or []:
        rows = [
            {"label": SOFA_STAT_LABELS[item["key"]], "home": str(item.get("home") or "0"), "away": str(item.get("away") or "0")}
            for grp in p.get("groups") or []
            for item in grp.get("statisticsItems") or []
            if item.get("key") in SOFA_STAT_LABELS
        ]
        if rows:
            by_period[str(p.get("period") or "ALL")] = rows
    if not by_period:
        return 0
    match.stats, match.period_stats = by_period.get("ALL") or next(iter(by_period.values())), by_period
    match.save(update_fields=["stats", "period_stats", "updated_at"])
    return 1


def sync_match_from_sofascore(match: Match, event: dict[str, Any] | None = None, include_lineups: bool = True) -> dict[str, int]:
    """Fetch & apply SofaScore header, optional lineups, incidents, stats & momentum graph."""
    provider = SofaScoreProvider()
    ev = event or find_sofascore_event_for_match(provider, match)
    if not ev or not ev.get("id"):
        return {"score": 0, "lineups": 0, "events": 0, "stats": 0, "graph": 0}
    ev_id = ev["id"]
    res = {"score": 1 if apply_sofascore_header(match, ev) else 0, "lineups": 0, "events": 0, "stats": 0, "graph": 0}
    tasks: list[tuple[str, Any, Any]] = [
        ("events", provider.fetch_incidents, apply_sofascore_incidents),
        ("stats", provider.fetch_statistics, apply_sofascore_statistics),
    ]
    if include_lineups:
        tasks.insert(0, ("lineups", provider.fetch_lineups, apply_sofascore_lineups))
    for key, fn, applier in tasks:
        with suppress(ProviderError):
            if payload := fn(ev_id):
                res[key] = applier(match, payload)
    with suppress(ProviderError):
        if (graph := provider.fetch_graph(ev_id)) and graph.get("graphPoints"):
            match.momentum_graph = graph
            match.save(update_fields=["momentum_graph", "updated_at"])
            res["graph"] = 1
    return res


__all__ = [
    "SOFA_STAT_LABELS",
    "apply_sofascore_header",
    "apply_sofascore_incidents",
    "apply_sofascore_lineups",
    "apply_sofascore_statistics",
    "find_sofascore_event_for_match",
    "sync_match_from_sofascore",
]
