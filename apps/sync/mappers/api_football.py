"""API-Football v3 raw JSON -> unified MatchDTO, LineupDTO, EventDTO (UTC)."""

from datetime import UTC, datetime
from typing import Any

from apps.sync.dto import EventDTO, LineupDTO, MatchDTO, TeamDTO
from apps.sync.mappings.positions import map_country_iso, map_event_type
from apps.sync.mappings.statuses import map_status


def map_fixtures(payload: dict[str, Any]) -> list[MatchDTO]:
    result: list[MatchDTO] = []
    for item in payload.get("response") or []:
        fx = item.get("fixture") or {}
        lg = item.get("league") or {}
        tms = item.get("teams") or {}
        goals = item.get("goals") or {}
        raw_dt = str(fx.get("date") or "").replace("Z", "+00:00")
        kickoff = datetime.fromisoformat(raw_dt).astimezone(UTC) if raw_dt else datetime.now(UTC)
        status_short = (fx.get("status") or {}).get("short", "NS")
        country_iso = map_country_iso(lg.get("country", ""))
        result.append(
            MatchDTO(
                provider="api_football",
                external_id=str(fx.get("id", "")),
                league_external_id=str(lg.get("id", "")),
                home_team=TeamDTO("api_football", str((tms.get("home") or {}).get("id", "")), (tms.get("home") or {}).get("name", ""), country=country_iso),
                away_team=TeamDTO("api_football", str((tms.get("away") or {}).get("id", "")), (tms.get("away") or {}).get("name", ""), country=country_iso),
                kickoff_at=kickoff,
                status=map_status("api_football", status_short),
                minute=(fx.get("status") or {}).get("elapsed"),
                home_score=goals.get("home"),
                away_score=goals.get("away"),
                round_name=lg.get("round") or "",
                referee=fx.get("referee") or "",
                venue_name=(fx.get("venue") or {}).get("name") or "",
            )
        )
    return result


def map_lineups(payload: dict[str, Any], match_external_id: str) -> list[LineupDTO]:
    result: list[LineupDTO] = []
    for item in payload.get("response") or []:
        team_id = str((item.get("team") or {}).get("id", ""))
        players: list[dict[str, Any]] = []
        for role_key, role_val in (("startXI", "starter"), ("substitutes", "bench")):
            for entry in item.get(role_key) or []:
                p = entry.get("player") or {}
                row, col = None, None
                if p.get("grid") and ":" in str(p["grid"]):
                    parts = str(p["grid"]).split(":")
                    if parts[0].isdigit() and parts[1].isdigit():
                        row, col = int(parts[0]), int(parts[1])
                players.append({
                    "external_id": str(p.get("id", "")),
                    "name": p.get("name", ""),
                    "shirt_number": p.get("number"),
                    "position": p.get("pos") or "",
                    "role": role_val,
                    "grid_row": row,
                    "grid_col": col,
                })
        result.append(
            LineupDTO(
                provider="api_football",
                match_external_id=match_external_id,
                team_external_id=team_id,
                formation=item.get("formation") or "",
                coach_name=(item.get("coach") or {}).get("name") or "",
                players=players,
            )
        )
    return result


def map_events(payload: dict[str, Any], match_external_id: str) -> list[EventDTO]:
    result: list[EventDTO] = []
    for idx, ev in enumerate(payload.get("response") or []):
        elapsed = int((ev.get("time") or {}).get("elapsed") or 0)
        extra = (ev.get("time") or {}).get("extra")
        etype = map_event_type(ev.get("detail") or ev.get("type") or "")
        team_id = str((ev.get("team") or {}).get("id", ""))
        p_name = (ev.get("player") or {}).get("name") or ""
        rel_name = (ev.get("assist") or {}).get("name") or ""
        result.append(
            EventDTO(
                provider="api_football",
                match_external_id=match_external_id,
                source_event_key=f"af:{match_external_id}:{elapsed}:{etype}:{team_id}:{idx}",
                minute=elapsed,
                extra_minute=extra,
                event_type=etype,
                team_external_id=team_id,
                player_name=p_name,
                related_player_name=rel_name,
                detail=ev.get("detail") or "",
            )
        )
    return result
