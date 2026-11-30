"""Sportmonks Football API v3 raw JSON -> unified MatchDTO and EventDTO (UTC)."""

from datetime import UTC, datetime
from typing import Any

from apps.sync.dto import EventDTO, MatchDTO, TeamDTO
from apps.sync.mappings.positions import map_event_type
from apps.sync.mappings.statuses import map_status


def _parse_sm_datetime(raw: str | None) -> datetime:
    if not raw:
        return datetime.now(UTC)
    cleaned = str(raw).replace(" ", "T").replace("Z", "+00:00")
    if "+" not in cleaned and "-" not in cleaned[10:]:
        cleaned += "+00:00"
    return datetime.fromisoformat(cleaned).astimezone(UTC)


def map_fixtures(payload: dict[str, Any]) -> list[MatchDTO]:
    """Map Sportmonks v3 /fixtures?include=participants;scores;state response to MatchDTO list."""
    result: list[MatchDTO] = []
    for fx in payload.get("data") or []:
        participants = fx.get("participants") or []
        home = next((p for p in participants if (p.get("meta") or {}).get("location") == "home"), None)
        away = next((p for p in participants if (p.get("meta") or {}).get("location") == "away"), None)
        if not home or not away:
            continue

        scores = fx.get("scores") or []
        h_score, a_score = None, None
        for sc in scores:
            if sc.get("description") in ("CURRENT", "2ND_HALF", "FT"):
                goal_val = (sc.get("score") or {}).get("goals")
                if (sc.get("score") or {}).get("participant") == "home":
                    h_score = goal_val
                elif (sc.get("score") or {}).get("participant") == "away":
                    a_score = goal_val

        state_code = (fx.get("state") or {}).get("developer_name") or (fx.get("state") or {}).get("short_name") or "NS"
        result.append(
            MatchDTO(
                provider="sportmonks",
                external_id=str(fx["id"]),
                league_external_id=str(fx.get("league_id", "")),
                home_team=TeamDTO("sportmonks", str(home["id"]), home.get("name", ""), short_name=home.get("short_code") or ""),
                away_team=TeamDTO("sportmonks", str(away["id"]), away.get("name", ""), short_name=away.get("short_code") or ""),
                kickoff_at=_parse_sm_datetime(fx.get("starting_at")),
                status=map_status("sportmonks", state_code),
                home_score=h_score,
                away_score=a_score,
            )
        )
    return result


def map_events(fixture_data: dict[str, Any]) -> list[EventDTO]:
    fx_id = str(fixture_data.get("id", ""))
    result: list[EventDTO] = []
    for ev in fixture_data.get("events") or []:
        ev_id = str(ev.get("id", ""))
        etype = map_event_type((ev.get("type") or {}).get("code") or ev.get("addition") or "")
        result.append(
            EventDTO(
                provider="sportmonks",
                match_external_id=fx_id,
                source_event_key=f"sm:{fx_id}:{ev_id}",
                minute=int(ev.get("minute") or 0),
                extra_minute=ev.get("extra_minute"),
                event_type=etype,
                team_external_id=str(ev.get("participant_id", "")),
                player_name=ev.get("player_name") or "",
                related_player_name=ev.get("related_player_name") or "",
                detail=ev.get("info") or "",
            )
        )
    return result
