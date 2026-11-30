"""Real ingestion tasks for ESPN Public Soccer with dynamic Season extraction, in-memory lookups & atomic writes."""

from collections.abc import Callable
from typing import Any

from django.db import transaction
from django.utils import timezone

from apps.leagues.models import League, Season
from apps.matches.models import Match
from apps.sync.mappers import espn as mapper
from apps.sync.matching.resolver import resolve_match
from apps.sync.providers.base import ProviderError
from apps.sync.providers.espn import ESPNProvider
from apps.sync.services.espn_summary import apply_espn_summary

ESPN_LEAGUES = [
    ("ksa.1", "Saudi Pro League", "دوري روشن السعودي", "SA"),
    ("egy.1", "Egyptian Premier League", "الدوري المصري الممتاز", "EG"),
    ("afc.champions", "AFC Champions League", "دوري أبطال آسيا", "AS"),
    ("caf.champions", "CAF Champions League", "دوري أبطال أفريقيا", "AF"),
    ("eng.1", "Premier League", "الدوري الإنجليزي الممتاز", "GB"),
    ("esp.1", "La Liga", "الدوري الإسباني", "ES"),
    ("ita.1", "Serie A", "الدوري الإيطالي", "IT"),
    ("ger.1", "Bundesliga", "الدوري الألماني", "DE"),
    ("fra.1", "Ligue 1", "الدوري الفرنسي", "FR"),
    ("uefa.champions", "UEFA Champions League", "دوري أبطال أوروبا", "EU"),
    ("usa.1", "MLS", "الدوري الأمريكي MLS", "US"),
]


def _extract_espn_season_label(raw: dict[str, Any]) -> str:
    """Extract season label dynamically from ESPN payload (season.displayName or season.year)."""
    leagues_meta = raw.get("leagues") or []
    season_obj = (leagues_meta[0].get("season") if leagues_meta else None) or raw.get("season") or {}
    if not season_obj and (raw.get("events") or []):
        season_obj = (raw["events"][0].get("season") or {})
    display = str(season_obj.get("displayName") or "").strip()
    if display:
        return display[:32]
    year = season_obj.get("year")
    if year and str(year).isdigit():
        yr = int(year)
        return f"{yr}/{str(yr + 1)[-2:]}"
    now_yr = timezone.now().year
    return f"{now_yr}/{str(now_yr + 1)[-2:]}"


def _ensure_current_season(league: League, label: str) -> Season:
    season, created = Season.objects.get_or_create(
        league=league, label=label, defaults={"is_current": True}
    )
    if created or not season.is_current:
        Season.objects.filter(league=league).exclude(pk=season.pk).update(is_current=False)
        if not season.is_current:
            season.is_current = True
            season.save(update_fields=["is_current", "updated_at"])
    return season


def run_fetch_fixtures(
    params: dict[str, Any] | None = None,
    on_progress: Callable[..., None] | None = None,
) -> dict[str, Any]:
    provider = ESPNProvider()
    created, updated, pending = 0, 0, 0
    samples: list[dict[str, str]] = []
    total = len(ESPN_LEAGUES)

    leagues_by_espn: dict[str, League] = {
        lg.espn_id: lg
        for lg in League.objects.exclude(espn_id__isnull=True).exclude(espn_id="")
        if lg.espn_id
    }
    existing_match_ids: set[str] = set(
        Match.objects.exclude(espn_id__isnull=True).exclude(espn_id="").values_list("espn_id", flat=True)
    )

    for idx, (slug, en, ar, country) in enumerate(ESPN_LEAGUES, start=1):
        if on_progress:
            on_progress(int((idx - 0.5) / total * 90), f"جاري جلب مباريات {ar} من ESPN...", f"طلب scoreboard لـ {slug}")
        try:
            raw = provider.fetch_scoreboard(slug)
        except ProviderError:
            continue
        dtos = mapper.map_scoreboard(raw, slug)
        season_label = _extract_espn_season_label(raw)

        with transaction.atomic():
            league = leagues_by_espn.get(slug)
            if not league:
                league, _ = League.objects.get_or_create(
                    espn_id=slug,
                    defaults={"name": en, "name_ar": ar, "country": country, "source": "espn", "is_featured": True},
                )
                leagues_by_espn[slug] = league
            season = _ensure_current_season(league, season_label)

            for dto in dtos:
                dto.home_team.country = country
                dto.away_team.country = country
                existed = dto.external_id in existing_match_ids
                match, pend = resolve_match(dto, league)
                if pend:
                    pending += 1
                    continue
                if match:
                    existing_match_ids.add(dto.external_id)
                    if not match.season_id:
                        match.season = season
                    if "home_score" not in (match.manual_locked_fields or []):
                        match.home_score = dto.home_score
                        match.away_score = dto.away_score
                        match.status = dto.status
                    match.save()
                    if existed:
                        updated += 1
                    else:
                        created += 1
                    if len(samples) < 15:
                        sc = f"{match.home_score} - {match.away_score}" if match.home_score is not None else "VS"
                        samples.append({
                            "type": "مباراة (ESPN)",
                            "title": f"{match.home_team} {sc} {match.away_team}",
                            "meta": f"{ar} · {season_label} · {match.get_status_display()}",
                        })
                    # Auto-fetch free /summary for LIVE matches (or missing lineups/stats)
                    if match.espn_id and (match.is_live_now or not match.stats):
                        try:
                            summary_raw = provider.fetch_summary(slug, match.espn_id)
                            apply_espn_summary(match, summary_raw)
                        except ProviderError:
                            pass
        if on_progress:
            on_progress(int(idx / total * 95), f"تمت معالجة {ar}", f"✔ {ar} ({season_label}): {len(dtos)} مباراة", created, updated)

    return {
        "created": created,
        "updated": updated,
        "pending": pending,
        "description": f"تم جلب {created + updated} مباراة حقيقية من ESPN عبر {total} دوري عربي وعالمي.",
        "samples": samples,
    }
