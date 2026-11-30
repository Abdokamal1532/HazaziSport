"""Real ingestion tasks for Football-Data.org with dynamic Season extraction, in-memory lookups & atomic writes."""

from collections.abc import Callable
from typing import Any

from django.db import transaction
from django.utils import timezone

from apps.leagues.models import League, Season, Standing
from apps.leagues.services.standing_service import rerank_season
from apps.matches.models import Match
from apps.sync.dto import TeamDTO
from apps.sync.mappers import football_data as mapper
from apps.sync.matching.resolver import resolve_match, resolve_team
from apps.sync.models import LeagueProviderMap
from apps.sync.providers.base import ProviderError
from apps.sync.providers.football_data import FootballDataProvider

FD_COMPETITIONS = [
    ("PL", "Premier League", "الدوري الإنجليزي الممتاز", "GB"),
    ("PD", "Primera Division", "الدوري الإسباني", "ES"),
    ("SA", "Serie A", "الدوري الإيطالي", "IT"),
    ("BL1", "Bundesliga", "الدوري الألماني", "DE"),
    ("FL1", "Ligue 1", "الدوري الفرنسي", "FR"),
    ("DED", "Eredivisie", "الدوري الهولندي", "NL"),
    ("PPL", "Primeira Liga", "الدوري البرتغالي", "PT"),
    ("BSA", "Campeonato Brasileiro Série A", "الدوري البرازيلي", "BR"),
    ("ELC", "Championship", "دوري البطولة الإنجليزية", "GB"),
    ("CL", "UEFA Champions League", "دوري أبطال أوروبا", "EU"),
    ("CLI", "Copa Libertadores", "كوبا ليبرتادوريس", "SA"),
    ("EC", "European Championship", "كأس أمم أوروبا", "EU"),
    ("WC", "FIFA World Cup", "كأس العالم FIFA", "INT"),
]


def extract_fd_season_label(raw: dict[str, Any]) -> str:
    """Derive season label dynamically from Football-Data season.startDate/endDate."""
    season_obj = raw.get("season") or {}
    if not season_obj and (raw.get("matches") or []):
        season_obj = (raw["matches"][0].get("season") or {})
    start = str(season_obj.get("startDate") or "")[:4]
    end = str(season_obj.get("endDate") or "")[:4]
    if start.isdigit() and end.isdigit():
        return start if start == end else f"{start}/{end[-2:]}"
    if start.isdigit():
        return f"{start}/{str(int(start) + 1)[-2:]}"
    now_yr = timezone.now().year
    return f"{now_yr}/{str(now_yr + 1)[-2:]}"


def _get_or_create_fd_league(
    code: str, name: str, name_ar: str, country: str, season_label: str = ""
) -> tuple[League, Season]:
    lmap = LeagueProviderMap.objects.select_related("league").filter(
        provider="football_data", external_id=code
    ).first()
    if lmap:
        league = lmap.league
    else:
        league, _ = League.objects.get_or_create(
            football_data_id=code,
            defaults={"name": name, "name_ar": name_ar, "country": country, "source": "football_data", "is_featured": True},
        )
        LeagueProviderMap.objects.get_or_create(provider="football_data", external_id=code, defaults={"league": league})

    label = season_label or f"{timezone.now().year}/{str(timezone.now().year + 1)[-2:]}"
    season, created = Season.objects.get_or_create(league=league, label=label, defaults={"is_current": True})
    if created or not season.is_current:
        Season.objects.filter(league=league).exclude(pk=season.pk).update(is_current=False)
        if not season.is_current:
            season.is_current = True
            season.save(update_fields=["is_current", "updated_at"])
    return league, season


def run_fetch_fixtures(
    params: dict[str, Any] | None = None,
    on_progress: Callable[..., None] | None = None,
) -> dict[str, Any]:
    """Fetch matches from Football-Data.org (supports live_only=True for 60s conditional polling)."""
    if (params or {}).get("live_only"):
        has_live = Match.objects.filter(
            football_data_id__isnull=False,
            status__in=[Match.StatusChoices.LIVE, Match.StatusChoices.HALFTIME],
        ).exclude(football_data_id="").exists()
        if not has_live:
            return {
                "created": 0,
                "updated": 0,
                "pending": 0,
                "description": "لا توجد مباريات مباشرة حالياً في البطولات الـ 12 — تم توفير الحصة (0 طلبات).",
                "samples": [],
            }
    provider = FootballDataProvider()
    created, updated, pending = 0, 0, 0
    samples: list[dict[str, str]] = []
    total = len(FD_COMPETITIONS)

    existing_match_ids: set[str] = set(
        Match.objects.exclude(football_data_id__isnull=True).exclude(football_data_id="").values_list("football_data_id", flat=True)
    )

    for idx, (code, en, ar, country) in enumerate(FD_COMPETITIONS, start=1):
        if on_progress:
            on_progress(int((idx - 0.5) / total * 90), f"جاري جلب مباريات {ar} ({code})...", f"GET /competitions/{code}/matches")
        try:
            raw = provider.fetch_matches(code)
        except ProviderError as exc:
            if exc.code in ("not_found", "plan_restricted"):
                continue
            raise
        season_label = extract_fd_season_label(raw)
        dtos = mapper.map_matches(raw, code)
        comp_meta = raw.get("competition") or {}

        with transaction.atomic():
            league, season = _get_or_create_fd_league(code, en, ar, country, season_label=season_label)
            if comp_meta.get("emblem") and not league.logo_url:
                league.logo_url = comp_meta["emblem"]
                league.save(update_fields=["logo_url", "updated_at"])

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
                            "type": "مباراة (Football-Data)",
                            "title": f"{match.home_team} {sc} {match.away_team}",
                            "meta": f"{ar} ({season_label}) · {match.get_status_display()}",
                        })
        if on_progress:
            on_progress(int(idx / total * 95), f"اكتمل حفظ مباريات {ar}", f"✔ {ar} ({season_label}): {len(dtos)} مباراة", created, updated)

    return {
        "created": created,
        "updated": updated,
        "pending": pending,
        "description": f"تم جلب {created + updated} مباراة حقيقية من Football-Data.org عبر {total} بطولة.",
        "samples": samples,
    }


def run_fetch_standings(
    params: dict[str, Any] | None = None,
    on_progress: Callable[..., None] | None = None,
) -> dict[str, Any]:
    """Fetch real standings tables from Football-Data.org with dynamic Season & atomic commits."""
    provider = FootballDataProvider()
    created, updated, pending = 0, 0, 0
    samples: list[dict[str, str]] = []
    total = len(FD_COMPETITIONS)

    for idx, (code, en, ar, country) in enumerate(FD_COMPETITIONS, start=1):
        if on_progress:
            on_progress(int((idx - 0.5) / total * 90), f"جاري جلب جدول ترتيب {ar}...", f"GET /competitions/{code}/standings")
        try:
            raw = provider.fetch_standings(code)
        except ProviderError as exc:
            if exc.code in ("not_found", "plan_restricted"):
                continue
            raise
        season_label = extract_fd_season_label(raw)
        dtos = mapper.map_standings(raw, code)

        with transaction.atomic():
            league, season = _get_or_create_fd_league(code, en, ar, country, season_label=season_label)
            for dto in dtos:
                team, pend = resolve_team(TeamDTO("football_data", dto.team_external_id, dto.team_name, country=country))
                if pend or not team:
                    pending += 1
                    continue
                _, is_new = Standing.objects.update_or_create(
                    season=season,
                    team=team,
                    defaults={
                        "rank": dto.rank, "played": dto.played, "won": dto.won, "drawn": dto.drawn, "lost": dto.lost,
                        "goals_for": dto.goals_for, "goals_against": dto.goals_against,
                        "goal_diff": dto.goals_for - dto.goals_against, "points": dto.points,
                        "form": dto.form, "source": "football_data",
                    },
                )
                if is_new:
                    created += 1
                else:
                    updated += 1
                if len(samples) < 15:
                    samples.append({
                        "type": "ترتيب (Football-Data)",
                        "title": f"#{dto.rank} {team.name} — {dto.points} نقطة",
                        "meta": f"{ar} ({season_label}) · لعب {dto.played} · ف {dto.won} · ت {dto.drawn} · خ {dto.lost}",
                    })
            rerank_season(season)
        if on_progress:
            on_progress(int(idx / total * 95), f"تم حفظ ترتيب {ar}", f"✔ {ar} ({season_label}): {len(dtos)} فريق", created, updated)

    return {
        "created": created,
        "updated": updated,
        "pending": pending,
        "description": f"تم جلب جداول الترتيب الحقيقية لـ {created + updated} فريق من Football-Data.org.",
        "samples": samples,
    }
