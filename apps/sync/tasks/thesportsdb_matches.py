"""TheSportsDB league standings and season fixtures ingestion (verbatim scores, badges, venues)."""

from datetime import UTC, datetime
from typing import Any

from apps.leagues.models import League, Season, Standing
from apps.matches.models import Match
from apps.sync.dto import MatchDTO, TeamDTO
from apps.sync.mappings.statuses import UnknownStatusError, map_status
from apps.sync.matching.resolver import resolve_match, resolve_team
from apps.sync.providers.thesportsdb import TheSportsDBProvider


def _int(value: Any, default: int = 0) -> int:
    text = str(value if value not in (None, "") else default)
    return int(text) if text.lstrip("-").isdigit() else default


def _team(ext_id: Any, name: str, badge: str, country: str = "") -> TeamDTO:
    return TeamDTO("thesportsdb", str(ext_id or ""), name or "", country=country, logo_url=badge or "")


def ingest_table(provider: TheSportsDBProvider, league: League, season_label: str = "") -> tuple[int, int, str]:
    """Save the league table rows. Returns (created, updated, season_label_used)."""
    rows = provider.lookup_table(league.thesportsdb_id, season_label).get("table") or []
    created = updated = 0
    label = season_label
    for row in rows:
        label = row.get("strSeason") or label or "current"
        season, _ = Season.objects.get_or_create(league=league, label=label, defaults={"is_current": True})
        team, pend = resolve_team(_team(row.get("idTeam"), row.get("strTeam"), row.get("strBadge"), league.country))
        if pend or not team:
            continue
        _, is_new = Standing.objects.update_or_create(
            season=season,
            team=team,
            defaults={
                "rank": _int(row.get("intRank"), 1),
                "played": _int(row.get("intPlayed")),
                "won": _int(row.get("intWin")),
                "drawn": _int(row.get("intDraw")),
                "lost": _int(row.get("intLoss")),
                "goals_for": _int(row.get("intGoalsFor")),
                "goals_against": _int(row.get("intGoalsAgainst")),
                "goal_diff": _int(row.get("intGoalDifference")),
                "points": _int(row.get("intPoints")),
                "form": (row.get("strForm") or "")[:5],
                "source": "thesportsdb",
            },
        )
        created, updated = (created + 1, updated) if is_new else (created, updated + 1)
    return created, updated, label


def _kickoff(ev: dict[str, Any]) -> datetime:
    stamp = str(ev.get("strTimestamp") or "")
    try:
        if stamp:
            return datetime.fromisoformat(stamp.replace("Z", "+00:00")).replace(tzinfo=UTC)
        return datetime.fromisoformat(f"{ev['dateEvent']}T{ev.get('strTime') or '00:00:00'}").replace(tzinfo=UTC)
    except (KeyError, ValueError):
        return datetime.now(UTC)


def _status(ev: dict[str, Any], has_score: bool) -> str:
    try:
        return map_status("thesportsdb", ev.get("strStatus") or "")
    except UnknownStatusError:
        return "finished" if has_score else "scheduled"


def ingest_events(provider: TheSportsDBProvider, league: League, season_label: str) -> tuple[int, int]:
    """Save every fixture TheSportsDB returns for a league season. Returns (created, updated)."""
    events = provider.fetch_events_season(league.thesportsdb_id, season_label).get("events") or []
    season, _ = Season.objects.get_or_create(league=league, label=season_label, defaults={"is_current": True})
    created = updated = 0
    for ev in events:
        home = _team(ev.get("idHomeTeam"), ev.get("strHomeTeam"), ev.get("strHomeTeamBadge"), league.country)
        away = _team(ev.get("idAwayTeam"), ev.get("strAwayTeam"), ev.get("strAwayTeamBadge"), league.country)
        if not (home.external_id and away.external_id and ev.get("idEvent")):
            continue
        h_score = _int(ev.get("intHomeScore"), -1)
        a_score = _int(ev.get("intAwayScore"), -1)
        has_score = h_score >= 0 and a_score >= 0
        dto = MatchDTO(
            provider="thesportsdb",
            external_id=str(ev["idEvent"]),
            league_external_id=league.thesportsdb_id,
            home_team=home,
            away_team=away,
            kickoff_at=_kickoff(ev),
            status=_status(ev, has_score),
            home_score=h_score if has_score else None,
            away_score=a_score if has_score else None,
            round_name=f"Round {ev['intRound']}" if ev.get("intRound") else "",
        )
        existed = Match.objects.filter(thesportsdb_id=dto.external_id).exists()
        match, pend = resolve_match(dto, league)
        if pend or not match:
            continue
        if not match.season_id:
            match.season = season
        if "home_score" not in (match.manual_locked_fields or []):
            match.home_score, match.away_score, match.status = dto.home_score, dto.away_score, dto.status
        match.save()
        created, updated = (created, updated + 1) if existed else (created + 1, updated)
    return created, updated
