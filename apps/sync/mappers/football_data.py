"""Football-Data.org raw JSON -> unified MatchDTO and StandingDTO (UTC)."""

from datetime import UTC, date, datetime
from typing import Any

from apps.sync.dto import MatchDTO, PlayerDTO, StandingDTO, TeamDTO
from apps.sync.mappings.positions import map_country_iso, map_position
from apps.sync.mappings.statuses import map_status


def map_matches(payload: dict[str, Any], competition_code: str) -> list[MatchDTO]:
    result: list[MatchDTO] = []
    for raw in payload.get("matches") or []:
        utc_raw = str(raw.get("utcDate") or "").replace("Z", "+00:00")
        kickoff = datetime.fromisoformat(utc_raw).astimezone(UTC) if utc_raw else datetime.now(UTC)
        h = raw.get("homeTeam") or {}
        a = raw.get("awayTeam") or {}
        ft = (raw.get("score") or {}).get("fullTime") or {}
        refs = raw.get("referees") or []
        ref_name = (refs[0].get("name") or "") if refs else ""
        result.append(
            MatchDTO(
                provider="football_data",
                external_id=str(raw["id"]),
                league_external_id=competition_code,
                home_team=TeamDTO(
                    "football_data",
                    str(h.get("id", "")),
                    h.get("name", ""),
                    short_name=h.get("tla") or "",
                    logo_url=h.get("crest") or "",
                ),
                away_team=TeamDTO(
                    "football_data",
                    str(a.get("id", "")),
                    a.get("name", ""),
                    short_name=a.get("tla") or "",
                    logo_url=a.get("crest") or "",
                ),
                kickoff_at=kickoff,
                status=map_status("football_data", raw.get("status", "SCHEDULED")),
                home_score=ft.get("home"),
                away_score=ft.get("away"),
                round_name=f"Matchday {raw.get('matchday')}" if raw.get("matchday") else "",
                referee=ref_name[:140],
                venue_name=(raw.get("venue") or "")[:160],
            )
        )
    return result


def map_standings(payload: dict[str, Any], competition_code: str) -> list[StandingDTO]:
    tables = payload.get("standings") or []
    total_table = next((t for t in tables if t.get("type") == "TOTAL"), tables[0] if tables else None)
    if not total_table:
        return []
    season_label = str((payload.get("season") or {}).get("startDate", ""))[:4] or "2026"
    rows: list[StandingDTO] = []
    for item in total_table.get("table") or []:
        tm = item.get("team") or {}
        rows.append(
            StandingDTO(
                provider="football_data",
                league_external_id=competition_code,
                season_label=season_label,
                team_external_id=str(tm.get("id", "")),
                team_name=tm.get("name", ""),
                rank=int(item.get("position", 1)),
                played=int(item.get("playedGames", 0)),
                won=int(item.get("won", 0)),
                drawn=int(item.get("draw", 0)),
                lost=int(item.get("lost", 0)),
                goals_for=int(item.get("goalsFor", 0)),
                goals_against=int(item.get("goalsAgainst", 0)),
                points=int(item.get("points", 0)),
                form=(item.get("form") or "").replace(",", "")[:5],
            )
        )
    return rows


def map_country(raw: str) -> str:
    return map_country_iso(raw)


def _parse_dob(raw: Any) -> date | None:
    if not raw:
        return None
    try:
        return date.fromisoformat(str(raw)[:10])
    except ValueError:
        return None


def map_teams_and_squads(
    payload: dict[str, Any], default_country: str = ""
) -> list[tuple[TeamDTO, dict[str, Any], list[PlayerDTO]]]:
    """Map Football-Data /competitions/{code}/teams into (TeamDTO, meta, list[PlayerDTO])."""
    out: list[tuple[TeamDTO, dict[str, Any], list[PlayerDTO]]] = []
    for raw in payload.get("teams") or []:
        tid = str(raw.get("id") or "")
        if not tid:
            continue
        area_name = (raw.get("area") or {}).get("name") or ""
        country = map_country_iso(area_name) or default_country
        coach_name = (raw.get("coach") or {}).get("name") or ""
        founded = raw.get("founded")
        founded_val = int(founded) if isinstance(founded, int) and 1800 <= founded <= 2100 else None
        team_dto = TeamDTO(
            provider="football_data",
            external_id=tid,
            name=raw.get("name") or raw.get("shortName") or f"Team {tid}",
            short_name=(raw.get("tla") or "")[:12],
            country=country,
            founded=founded_val,
            venue_name=raw.get("venue") or "",
            coach_name=coach_name[:140],
            logo_url=raw.get("crest") or "",
            website=(raw.get("website") or "")[:300],
            address=(raw.get("address") or "")[:255],
            club_colors=(raw.get("clubColors") or "")[:120],
        )
        meta = {
            "coach_name": coach_name[:140],
            "founded": founded_val,
        }
        players: list[PlayerDTO] = []
        for p in raw.get("squad") or []:
            pid = str(p.get("id") or "")
            if not pid or not p.get("name"):
                continue
            raw_clean = {k: v for k, v in p.items() if v not in (None, "")}
            raw_clean["club"] = team_dto.name
            players.append(
                PlayerDTO(
                    provider="football_data",
                    external_id=pid,
                    name=p["name"],
                    team_external_id=tid,
                    position=map_position(p.get("position") or ""),
                    position_detail=(p.get("position") or "")[:80],
                    nationality=map_country_iso(p.get("nationality") or ""),
                    birth_date=_parse_dob(p.get("dateOfBirth")),
                    raw_api_data=raw_clean,
                )
            )
        out.append((team_dto, meta, players))
    return out
