"""Verbatim upserts of TheSportsDB leagues, venues and team extras (every field + every image URL)."""

from typing import Any

from apps.leagues.models import League
from apps.sync.mappings.positions import map_country_iso
from apps.teams.models import Team, Venue


def _clean(raw: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in raw.items() if v not in (None, "", "0", 0)}


def fanart_list(raw: dict[str, Any]) -> list[str]:
    return [raw[k] for k in ("strFanart1", "strFanart2", "strFanart3", "strFanart4") if raw.get(k)]


def social_dict(raw: dict[str, Any]) -> dict[str, str]:
    pairs = (
        ("website", "strWebsite"), ("facebook", "strFacebook"), ("twitter", "strTwitter"),
        ("instagram", "strInstagram"), ("youtube", "strYoutube"), ("rss", "strRSS"),
    )
    return {k: str(raw[src]).strip() for k, src in pairs if raw.get(src)}


def _url(value: Any) -> str:
    text = str(value or "").strip()
    if text and not text.startswith(("http://", "https://")):
        text = f"https://{text}"
    return text[:300]


def _id_is_free(model: Any, field: str, value: str, pk: int | None) -> bool:
    """External-ID columns are unique; only assign when no other row already owns the value."""
    return not model.objects.filter(**{field: value}).exclude(pk=pk).exists()


def _find_league(ext_id: str, af_id: str, raw: dict[str, Any], country: str) -> League | None:
    """Match by TheSportsDB ID, API-Football ID, then name/alternate-name within the same country."""
    league = League.objects.filter(thesportsdb_id=ext_id).first()
    if not league and af_id:
        league = League.objects.filter(api_football_id=af_id).first()
    if league or not country:
        return league
    names = [raw.get("strLeague") or ""] + [a.strip() for a in (raw.get("strLeagueAlternate") or "").split(",")]
    for name in filter(None, names):
        league = League.objects.filter(name__iexact=name, country=country).first()
        if league:
            return league
    return None


def upsert_league(raw: dict[str, Any]) -> tuple[League | None, bool]:
    """Create/update a League from a TheSportsDB league row. Returns (league, created)."""
    ext_id = str(raw.get("idLeague") or "")
    name = raw.get("strLeague") or ""
    if not ext_id or not name:
        return None, False
    af_id = str(raw.get("idAPIfootballv3") or "")
    country = map_country_iso(raw.get("strCountry", ""))
    league = _find_league(ext_id, af_id, raw, country)
    created = league is None
    if created:
        league = League(name=name, source="thesportsdb", country=country)
    if _id_is_free(League, "thesportsdb_id", ext_id, league.pk):
        league.thesportsdb_id = ext_id
    if af_id and not league.api_football_id and _id_is_free(League, "api_football_id", af_id, league.pk):
        league.api_football_id = af_id
    if created:
        league.type = "cup" if str(raw.get("idCup")) == "1" else "league"
    league.logo_url = raw.get("strBadge") or raw.get("strLogo") or league.logo_url
    league.banner_url = raw.get("strBanner") or league.banner_url
    league.poster_url = raw.get("strPoster") or league.poster_url
    league.trophy_url = raw.get("strTrophy") or league.trophy_url
    league.website = _url(raw.get("strWebsite")) or league.website
    league.description = raw.get("strDescriptionEN") or league.description
    year = str(raw.get("intFormedYear") or "")
    league.formed_year = int(year) if year.isdigit() and int(year) > 1800 else league.formed_year
    league.fanart_urls = fanart_list(raw) or league.fanart_urls
    league.social_links = {**(league.social_links or {}), **social_dict(raw)}
    league.raw_api_data = {**(league.raw_api_data or {}), **_clean(raw)}
    league.save()
    return league, created


def upsert_venue(raw: dict[str, Any]) -> tuple[Venue | None, bool]:
    """Create/update a Venue from a lookupvenue row (capacity, images, map, description...)."""
    ext_id = str(raw.get("idVenue") or "")
    name = raw.get("strVenue") or ""
    if not ext_id or not name:
        return None, False
    venue = Venue.objects.filter(thesportsdb_id=ext_id).first() or Venue.objects.filter(name__iexact=name).first()
    created = venue is None
    if created:
        venue = Venue(name=name)
    venue.thesportsdb_id = ext_id
    venue.city = (raw.get("strLocation") or venue.city)[:120]
    venue.country = map_country_iso(raw.get("strCountry", "")) or venue.country
    cap = str(raw.get("intCapacity") or "")
    venue.capacity = int(cap) if cap.isdigit() else venue.capacity
    venue.thumb_url = raw.get("strThumb") or venue.thumb_url
    venue.logo_url = raw.get("strLogo") or venue.logo_url
    venue.map_url = raw.get("strMap") or venue.map_url
    venue.website = _url(raw.get("strWebsite")) or venue.website
    venue.description = raw.get("strDescriptionEN") or venue.description
    venue.timezone_name = (raw.get("strTimezone") or venue.timezone_name)[:60]
    year = str(raw.get("intFormedYear") or "")
    venue.formed_year = int(year) if year.isdigit() and int(year) > 1000 else venue.formed_year
    venue.fanart_urls = fanart_list(raw) or venue.fanart_urls
    venue.raw_api_data = {**(venue.raw_api_data or {}), **_clean(raw)}
    venue.save()
    return venue, created


def apply_team_extras(team: Team, raw: dict[str, Any]) -> None:
    """Persist every extra TheSportsDB team field (description, fanart, socials, raw JSON, images)."""
    team.description = raw.get("strDescriptionEN") or team.description
    team.fanart_urls = fanart_list(raw) or team.fanart_urls
    team.social_links = {**(team.social_links or {}), **social_dict(raw)}
    team.raw_api_data = {**(team.raw_api_data or {}), **_clean(raw)}
    colors = " / ".join(raw[k] for k in ("strColour1", "strColour2", "strColour3") if raw.get(k))
    team.club_colors = colors[:120] or team.club_colors
    team.address = (raw.get("strLocation") or team.address)[:255]
    team.logo_url = raw.get("strBadge") or raw.get("strLogo") or team.logo_url
    team.banner_url = raw.get("strBanner") or team.banner_url
    team.jersey_url = raw.get("strEquipment") or team.jersey_url
    if raw.get("idESPN") and not team.espn_id and _id_is_free(Team, "espn_id", str(raw["idESPN"]), team.pk):
        team.espn_id = str(raw["idESPN"])
    af = str(raw.get("idAPIfootball") or "")
    if af and not team.api_football_id and _id_is_free(Team, "api_football_id", af, team.pk):
        team.api_football_id = af
    team.save()
