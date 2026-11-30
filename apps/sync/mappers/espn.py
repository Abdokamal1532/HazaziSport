"""ESPN Public Soccer raw JSON -> unified MatchDTO (UTC)."""

from datetime import UTC, datetime
from typing import Any

from apps.sync.dto import MatchDTO, TeamDTO
from apps.sync.mappings.statuses import map_status


def map_scoreboard(payload: dict[str, Any], league_slug: str) -> list[MatchDTO]:
    result: list[MatchDTO] = []
    for ev in payload.get("events") or []:
        comp = (ev.get("competitions") or [{}])[0]
        competitors = comp.get("competitors") or []
        home = next((c for c in competitors if c.get("homeAway") == "home"), None)
        away = next((c for c in competitors if c.get("homeAway") == "away"), None)
        if not home or not away:
            continue
        raw_dt = str(ev.get("date") or "").replace("Z", "+00:00")
        kickoff = datetime.fromisoformat(raw_dt).astimezone(UTC) if raw_dt else datetime.now(UTC)
        st_name = ((ev.get("status") or {}).get("type") or {}).get("name", "STATUS_SCHEDULED")
        h_score = int(home["score"]) if str(home.get("score") or "").isdigit() else None
        a_score = int(away["score"]) if str(away.get("score") or "").isdigit() else None
        result.append(
            MatchDTO(
                provider="espn",
                external_id=str(ev.get("id", "")),
                league_external_id=league_slug,
                home_team=TeamDTO(
                    "espn",
                    str(home.get("id", "")),
                    (home.get("team") or {}).get("displayName", ""),
                    logo_url=(home.get("team") or {}).get("logo") or "",
                ),
                away_team=TeamDTO(
                    "espn",
                    str(away.get("id", "")),
                    (away.get("team") or {}).get("displayName", ""),
                    logo_url=(away.get("team") or {}).get("logo") or "",
                ),
                kickoff_at=kickoff,
                status=map_status("espn", st_name),
                home_score=h_score,
                away_score=a_score,
                venue_name=(comp.get("venue") or {}).get("fullName") or "",
            )
        )
    return result
