"""TheSportsDB raw JSON -> unified DTOs."""

from datetime import date
from typing import Any

from apps.sync.dto import PlayerDTO, TeamDTO
from apps.sync.mappings.positions import map_country_iso, map_position


def map_teams(payload: dict[str, Any]) -> list[TeamDTO]:
    items = payload.get("teams") or []
    result: list[TeamDTO] = []
    for raw in items:
        if not raw.get("idTeam"):
            continue
        founded = int(raw["intFormedYear"]) if str(raw.get("intFormedYear") or "").isdigit() else None
        website_raw = (raw.get("strWebsite") or "").strip()
        if website_raw and not website_raw.startswith(("http://", "https://")):
            website_raw = f"https://{website_raw}"
        result.append(
            TeamDTO(
                provider="thesportsdb",
                external_id=str(raw["idTeam"]),
                name=raw.get("strTeam", ""),
                short_name=(raw.get("strTeamShort") or raw.get("strTeam", "")[:3]).upper(),
                country=map_country_iso(raw.get("strCountry", "")),
                founded=founded,
                venue_name=raw.get("strStadium", ""),
                logo_url=raw.get("strBadge") or raw.get("strLogo") or "",
                banner_url=raw.get("strBanner") or "",
                jersey_url=raw.get("strEquipment") or "",
                website=website_raw[:300],
            )
        )
    return result


def map_players(payload: dict[str, Any]) -> list[PlayerDTO]:
    items = payload.get("player") or []
    result: list[PlayerDTO] = []
    for raw in items:
        if not raw.get("idPlayer"):
            continue
        bdate = None
        if raw.get("dateBorn"):
            try:
                bdate = date.fromisoformat(str(raw["dateBorn"])[:10])
            except ValueError:
                bdate = None
        shirt = int(raw["strNumber"]) if str(raw.get("strNumber") or "").isdigit() else None
        social = {
            k: str(raw.get(src)).strip()
            for k, src in (
                ("instagram", "strInstagram"),
                ("twitter", "strTwitter"),
                ("facebook", "strFacebook"),
                ("youtube", "strYoutube"),
            )
            if raw.get(src)
        }
        raw_clean = {k: v for k, v in raw.items() if v not in (None, "", "0")}
        result.append(
            PlayerDTO(
                provider="thesportsdb",
                external_id=str(raw["idPlayer"]),
                name=raw.get("strPlayer", ""),
                team_external_id=str(raw.get("idTeam", "")),
                position=map_position(raw.get("strPosition", "")),
                position_detail=(raw.get("strPosition") or "")[:80],
                shirt_number=shirt,
                nationality=map_country_iso(raw.get("strNationality", "")),
                birth_date=bdate,
                birth_location=(raw.get("strBirthLocation") or "")[:160],
                preferred_foot=(raw.get("strSide") or "")[:32],
                status=(raw.get("strStatus") or "")[:60],
                signing_fee=(raw.get("strSigning") or "")[:80],
                wage=(raw.get("strWage") or "")[:80],
                agent=(raw.get("strAgent") or "")[:120],
                bio=raw.get("strDescriptionEN") or "",
                height=(raw.get("strHeight") or "")[:24],
                weight=(raw.get("strWeight") or "")[:24],
                thumb=raw.get("strThumb") or raw.get("strCutout") or raw.get("strRender") or "",
                cutout_url=raw.get("strCutout") or raw.get("strRender") or "",
                banner_url=raw.get("strBanner") or raw.get("strFanart1") or "",
                social_links=social,
                raw_api_data=raw_clean,
            )
        )
    return result
