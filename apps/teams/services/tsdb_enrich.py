"""Two-mode team enrichment: Fast 2-4s (ESPN + API-Football + TheSportsDB) & optional TheSportsDB missing-photos mode."""

from datetime import timedelta
from typing import Any

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.matches.models import Match
from apps.players.models import Player
from apps.sync.mappers import thesportsdb as tsdb_mapper
from apps.sync.mappings.positions import map_country_iso
from apps.sync.matching.resolver import _enrich_player_fields, resolve_player
from apps.sync.matching.similarity import name_similarity
from apps.sync.providers.base import ProviderError
from apps.sync.providers.thesportsdb import TheSportsDBProvider
from apps.sync.quota import QuotaExceededError, get_usage
from apps.sync.services.tsdb_ingest import apply_team_extras, upsert_venue
from apps.teams.models import Team
from apps.teams.services.squad_enrich import (
    clean_club_name,
    enrich_from_api_football_squad,
    enrich_from_espn_roster,
)

ISO_TO_COUNTRY_NAME: dict[str, str] = {
    "GB": "England", "ES": "Spain", "IT": "Italy", "DE": "Germany", "FR": "France",
    "SA": "Saudi Arabia", "EG": "Egypt", "BR": "Brazil", "PT": "Portugal", "NL": "Netherlands",
    "MA": "Morocco", "DZ": "Algeria", "TN": "Tunisia", "QA": "Qatar", "AE": "United Arab Emirates",
    "SD": "Sudan", "US": "USA", "AR": "Argentina", "TR": "Turkey", "BE": "Belgium",
}

LEAGUE_TO_TSDB_NAME: dict[str, str] = {
    "Bundesliga": "German Bundesliga",
    "Primera Division": "Spanish La Liga",
    "La Liga": "Spanish La Liga",
    "Serie A": "Italian Serie A",
    "Premier League": "English Premier League",
    "Ligue 1": "French Ligue 1",
    "Eredivisie": "Dutch Eredivisie",
    "Primeira Liga": "Portuguese Primeira Liga",
}


def _af_reset_countdown() -> str:
    """Return remaining hours and minutes until 00:00 UTC when API-Football daily quota resets."""
    now = timezone.now()
    next_midnight = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    rem_mins = max(1, int((next_midnight - now).total_seconds() // 60))
    hours, mins = divmod(rem_mins, 60)
    return f"{hours} ساعة و {mins} دقيقة"


def _af_quota_note(missing_photos: int) -> str:
    if missing_photos <= 0:
        return ""
    af_used, af_lim, _ = get_usage("api_football")
    if af_used >= af_lim:
        return (
            f" (ما زال {missing_photos} لاعب بدون صورة لأن رصيد API-Football اليومي {af_used}/{af_lim} انتهى — "
            f"سيتجدد تلقائياً بعد {_af_reset_countdown()}، أو يمكنك جلب الصور الآن عبر زر TheSportsDB البديل)"
        )
    return f" (ما زال {missing_photos} لاعب بدون صورة)"


def _find_tsdb_team_fast(provider: TheSportsDBProvider, team: Team) -> dict[str, Any] | None:
    """At most 2 fast requests (lookup_team OR country/mapped primary league)."""
    if team.thesportsdb_id:
        rows = provider.lookup_team(team.thesportsdb_id).get("teams") or []
        return rows[0] if rows else None

    def _pick(candidates: list[dict[str, Any]]) -> dict[str, Any] | None:
        cleaned_target = clean_club_name(team.name)
        scored = sorted(
            (
                (
                    max(
                        name_similarity(team.name, r.get("strTeam", "")),
                        name_similarity(cleaned_target, clean_club_name(r.get("strTeam", ""))),
                    ),
                    r,
                )
                for r in candidates
            ),
            key=lambda x: x[0],
            reverse=True,
        )
        return scored[0][1] if scored and scored[0][0] >= 75.0 else None

    primary_league = (
        Match.objects.filter(Q(home_team=team) | Q(away_team=team))
        .values_list("league__name", flat=True)
        .first()
    )
    if primary_league:
        tsdb_lg = LEAGUE_TO_TSDB_NAME.get(primary_league, primary_league)
        found = _pick(provider.fetch_teams_by_league(tsdb_lg).get("teams") or [])
        if found:
            return found

    country_name = ISO_TO_COUNTRY_NAME.get((team.country or "").upper(), "")
    if country_name:
        return _pick(provider.fetch_teams_by_country(country_name).get("teams") or [])
    return None


def _enrich_missing_photos_tsdb(team: Team) -> tuple[bool, str]:
    """Option 2 (Explicit fallback ~1 min): 1 search_player call per missing-photo player with club/nat check."""
    missing = list(team.players.filter(cutout_url="", thumb="").order_by("name"))
    if not missing:
        return True, f"جميع لاعبي «{team.name}» لديهم صور بالفعل ✔"

    provider = TheSportsDBProvider()
    provider.max_retries = 1
    provider.timeout_seconds = 6.0
    cleaned_team = clean_club_name(team.name)
    updated, stopped_429 = 0, False

    for p in missing:
        try:
            dtos = tsdb_mapper.map_players(provider.search_player(p.name))
        except (ProviderError, QuotaExceededError) as exc:
            if isinstance(exc, QuotaExceededError) or exc.code == "rate_limited":
                stopped_429 = True
                break
            continue

        matched = None
        for d in dtos:
            if str(d.raw_api_data.get("strSport", "Soccer")).lower() != "soccer":
                continue
            cand_team = clean_club_name(str(d.raw_api_data.get("strTeam", "")))
            cand_nat = map_country_iso(str(d.raw_api_data.get("strNationality", "")))
            club_ok = bool(cand_team and name_similarity(cleaned_team, cand_team) >= 60.0)
            nat_ok = bool(p.nationality and cand_nat and cand_nat.upper() == p.nationality.upper())
            if (club_ok or nat_ok) and (d.cutout_url or d.thumb):
                matched = d
                break

        if matched:
            with transaction.atomic():
                if (
                    matched.external_id
                    and not p.thesportsdb_id
                    and not Player.objects.filter(thesportsdb_id=matched.external_id).exclude(pk=p.pk).exists()
                ):
                    p.thesportsdb_id = matched.external_id
                    p.save(update_fields=["thesportsdb_id", "updated_at"])
                _enrich_player_fields(p, matched)
                updated += 1

    remaining = team.players.filter(cutout_url="", thumb="").count()
    stop_note = " — تم التوقف مؤقتاً بسبب حد الطلبات (429) وحفظ كل ما تم جلبه" if stopped_429 else ""
    if updated == 0:
        return False, f"لم تُعثر على صور مطابقة في TheSportsDB لـ «{team.name}» (متبقي {remaining} بدون صورة){stop_note}."
    return True, f"تم جلب صور {updated} لاعب لـ «{team.name}» من TheSportsDB ✔ (متبقي {remaining} بدون صورة){stop_note}."


def enrich_team_from_thesportsdb(team: Team, force_tsdb_players: bool = False) -> tuple[bool, str]:
    """Option 1: Fast 2-4s (ESPN + API-Football + TheSportsDB). Option 2: force_tsdb_players=True (~1 min)."""
    if force_tsdb_players:
        return _enrich_missing_photos_tsdb(team)

    total_created, total_updated = 0, 0
    sources_used: list[str] = []

    c_espn, u_espn = enrich_from_espn_roster(team)
    if c_espn or u_espn:
        total_created, total_updated = total_created + c_espn, total_updated + u_espn
        sources_used.append("ESPN")

    c_af, u_af = enrich_from_api_football_squad(team)
    if c_af or u_af:
        total_created, total_updated = total_created + c_af, total_updated + u_af
        sources_used.append("API-Football")

    needs_tsdb = not (team.logo_url and team.jersey_url and team.venue and team.venue.thumb_url)
    if needs_tsdb:
        provider = TheSportsDBProvider()
        provider.max_retries = 1
        provider.timeout_seconds = 5.0
        raw_team = None
        try:
            raw_team = _find_tsdb_team_fast(provider, team)
        except (ProviderError, QuotaExceededError):
            raw_team = None

        if raw_team:
            ext_id = str(raw_team.get("idTeam") or "")
            venue_id = str(raw_team.get("idVenue") or "")
            venue_data, players_data = None, None
            try:
                if venue_id and not (team.venue and team.venue.thumb_url):
                    venue_data = provider.lookup_venue(venue_id)
                if ext_id:
                    players_data = provider.fetch_players_by_team(ext_id)
            except (ProviderError, QuotaExceededError):
                pass
            with transaction.atomic():
                if (
                    ext_id
                    and not team.thesportsdb_id
                    and not Team.objects.filter(thesportsdb_id=ext_id).exclude(pk=team.pk).exists()
                ):
                    team.thesportsdb_id = ext_id
                apply_team_extras(team, raw_team)
                if venue_data and (venue_data.get("venues") or []):
                    venue, _ = upsert_venue(venue_data["venues"][0])
                    if venue:
                        team.venue = venue
                        team.save(update_fields=["venue", "updated_at"])
                if players_data:
                    existing_ids = set(
                        Player.objects.exclude(thesportsdb_id__isnull=True)
                        .exclude(thesportsdb_id="")
                        .values_list("thesportsdb_id", flat=True)
                    )
                    for dto in tsdb_mapper.map_players(players_data):
                        existed = dto.external_id in existing_ids
                        player, pend = resolve_player(dto, team=team)
                        if pend or not player:
                            continue
                        existing_ids.add(dto.external_id)
                        total_created, total_updated = (
                            (total_created, total_updated + 1) if existed else (total_created + 1, total_updated)
                        )
            sources_used.append("TheSportsDB")
    elif not team.logo_url and team.crest_url:
        team.logo_url = team.crest_url
        team.save(update_fields=["logo_url", "updated_at"])
        sources_used.append("CDN")

    missing_photos = team.players.filter(cutout_url="", thumb="").count()
    missing_shirts = team.players.filter(shirt_number__isnull=True).count()
    quota_note = _af_quota_note(missing_photos)

    if not sources_used:
        total_p = team.players.count()
        if total_p > 0 and missing_photos == 0 and missing_shirts == 0 and team.logo_url:
            return True, f"جميع بيانات وصور وأرقام قمصان «{team.name}» ({total_p} لاعب) مكتملة بالفعل ✔"
        return (
            False,
            f"لم يتم تحديث بيانات جديدة لنادي «{team.name}»{quota_note or f' (متبقي {missing_photos} بدون صورة و {missing_shirts} بدون رقم قميص)'}.",
        )

    src_txt = " + ".join(sources_used)
    return True, f"تم تحديث «{team.name}» عبر ({src_txt}): +{total_created} جديد · ↻ {total_updated} محدّث{quota_note}"
