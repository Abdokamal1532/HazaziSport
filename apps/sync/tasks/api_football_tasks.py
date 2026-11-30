"""Real ingestion tasks for API-Football v3: daily fixtures, pre-match lineups & live events (with subst sync)."""

from collections.abc import Callable
from datetime import timedelta
from typing import Any

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.leagues.models import League
from apps.matches.models import Match
from apps.sync.mappers import api_football as mapper
from apps.sync.matching.resolver import resolve_match
from apps.sync.providers.api_football import ApiFootballProvider
from apps.sync.providers.base import ProviderError
from apps.sync.services.lineup_apply import (
    apply_api_football_statistics,
    apply_events_with_subst,
    apply_lineups,
)


def run_fetch_fixtures(
    params: dict[str, Any] | None = None,
    on_progress: Callable[..., None] | None = None,
) -> dict[str, Any]:
    """Fetch world fixtures for today (single daily call) with in-memory lookups & atomic batching."""
    provider = ApiFootballProvider()
    date_str = (params or {}).get("date") or timezone.now().date().isoformat()
    if on_progress:
        on_progress(25, f"جاري طلب جميع مباريات يوم {date_str} من API-Football...", f"GET /fixtures?date={date_str}")

    raw = provider.fetch_fixtures_by_date(date_str)
    errors = raw.get("errors")
    if errors and not raw.get("response"):
        raise ProviderError("plan_restricted", f"تنبيه من خطة API-Football: {errors}", str(errors))

    dtos = mapper.map_fixtures(raw)
    if on_progress:
        on_progress(55, f"تم استلام {len(dtos)} مباراة — جاري المطابقة والحفظ...", f"استلام {len(dtos)} مباراة من API-Football")

    created, updated, pending = 0, 0, 0
    samples: list[dict[str, str]] = []
    raw_items = {str((it.get("league") or {}).get("id", "")): (it.get("league") or {}) for it in (raw.get("response") or [])}

    # Preload existing Leagues & Match external IDs in memory before loop
    leagues_by_ext: dict[str, League] = {
        lg.api_football_id: lg
        for lg in League.objects.exclude(api_football_id__isnull=True).exclude(api_football_id="")
        if lg.api_football_id
    }
    existing_match_ids: set[str] = set(
        Match.objects.exclude(api_football_id__isnull=True).exclude(api_football_id="").values_list("api_football_id", flat=True)
    )

    with transaction.atomic():
        for dto in dtos:
            lg_info = raw_items.get(dto.league_external_id, {})
            league = leagues_by_ext.get(dto.league_external_id)
            if not league:
                league, _ = League.objects.get_or_create(
                    api_football_id=dto.league_external_id,
                    defaults={
                        "name": lg_info.get("name") or f"League {dto.league_external_id}",
                        "country": dto.home_team.country,
                        "logo_url": lg_info.get("logo") or "",
                        "flag_url": lg_info.get("flag") or "",
                        "source": "api_football",
                    },
                )
                leagues_by_ext[dto.league_external_id] = league
            elif (lg_info.get("logo") and not league.logo_url) or (lg_info.get("flag") and not league.flag_url):
                league.logo_url = league.logo_url or (lg_info.get("logo") or "")
                league.flag_url = league.flag_url or (lg_info.get("flag") or "")
                league.save(update_fields=["logo_url", "flag_url", "updated_at"])

            existed = dto.external_id in existing_match_ids
            match, pend = resolve_match(dto, league)
            if pend:
                pending += 1
                continue
            if match:
                existing_match_ids.add(dto.external_id)
                if "home_score" not in (match.manual_locked_fields or []):
                    match.home_score = dto.home_score
                    match.away_score = dto.away_score
                    match.status = dto.status
                    match.minute = dto.minute
                    match.save(update_fields=["home_score", "away_score", "status", "minute", "updated_at"])
                if existed:
                    updated += 1
                else:
                    created += 1
                if len(samples) < 15:
                    sc = f"{match.home_score} - {match.away_score}" if match.home_score is not None else "VS"
                    samples.append({
                        "type": "مباراة (API-Football)",
                        "title": f"{match.home_team} {sc} {match.away_team}",
                        "meta": f"{league.name} · {match.get_status_display()} · {date_str}",
                    })

    if on_progress:
        on_progress(95, "اكتمل حفظ مباريات API-Football", f"✔ تم حفظ {created} جديد و {updated} محدَّث", created, updated)

    return {
        "created": created,
        "updated": updated,
        "pending": pending,
        "description": f"تم جلب وحفظ {created + updated} مباراة حقيقية من API-Football ({date_str}).",
        "samples": samples,
    }


def run_fetch_upcoming_lineups(
    params: dict[str, Any] | None = None,
    on_progress: Callable[..., None] | None = None,
) -> dict[str, Any]:
    """Fetch official lineups & formations ONLY for matches kicking off within 60 mins (+10-min recheck)."""
    provider = ApiFootballProvider()
    now = timezone.now()
    window_end = now + timedelta(minutes=60)
    recheck_cutoff = now - timedelta(minutes=20)

    needs_lineup = Q(has_lineups=False) | Q(
        has_lineups=True,
        kickoff_at__lte=now + timedelta(minutes=15),
        lineups_updated_at__lte=recheck_cutoff,
    )
    featured_only = Q(is_featured=True) | Q(league__is_featured=True)
    upcoming = list(
        Match.objects.select_related("home_team", "away_team", "league")
        .filter(
            api_football_id__isnull=False,
            status=Match.StatusChoices.SCHEDULED,
            kickoff_at__gte=now - timedelta(minutes=10),
            kickoff_at__lte=window_end,
        )
        .filter(featured_only)
        .filter(needs_lineup)
        .exclude(api_football_id="")[:10]
    )

    updated = 0
    samples: list[dict[str, str]] = []
    total = max(1, len(upcoming))

    for idx, match in enumerate(upcoming, start=1):
        if on_progress:
            on_progress(int(idx / total * 90), f"جاري جلب تشكيلة {match} ({idx}/{len(upcoming)})...", f"GET /fixtures/lineups?fixture={match.api_football_id}")
        raw = provider.fetch_lineups(match.api_football_id or "")
        lineups = raw.get("response") or []
        if not lineups:
            continue
        with transaction.atomic():
            apply_lineups(match, lineups)
            match.has_lineups = True
            match.lineups_updated_at = timezone.now()
            match.save(update_fields=["has_lineups", "lineups_updated_at", "updated_at"])
            updated += 1
        samples.append({"type": "تشكيلة (API-Football)", "title": str(match), "meta": f"تشكيلة مؤكدة ({len(lineups)} فريق)"})

    return {
        "created": 0,
        "updated": updated,
        "pending": 0,
        "description": f"تم تحديث التشكيلات الرسمية لـ {updated} مباراة من أصل {len(upcoming)} مباراة قريبة من الانطلاق.",
        "samples": samples,
    }


def run_fetch_live_events(
    params: dict[str, Any] | None = None,
    on_progress: Callable[..., None] | None = None,
) -> dict[str, Any]:
    """Conditional 1-call live updater: returns immediately (0 API calls) if no live matches exist."""
    live_qs = Match.objects.select_related("home_team", "away_team", "league").filter(
        status__in=[Match.StatusChoices.LIVE, Match.StatusChoices.HALFTIME]
    )
    if not live_qs.exists():
        return {
            "created": 0,
            "updated": 0,
            "pending": 0,
            "description": "لا توجد مباريات مباشرة حالياً — تم توفير رصيد API-Football (0 طلبات).",
            "samples": [],
        }

    provider = ApiFootballProvider()
    if on_progress:
        on_progress(25, "جاري تحديث كل المباريات المباشرة بطلب واحد (live=all)...", "GET /fixtures?live=all")

    raw = provider.fetch_live_all()
    items = raw.get("response") or []
    matches_by_af = {
        m.api_football_id: m
        for m in live_qs.exclude(api_football_id__isnull=True).exclude(api_football_id="")
        if m.api_football_id
    }
    created_events, updated_matches = 0, 0

    with transaction.atomic():
        for item in items:
            fx = item.get("fixture") or {}
            af_id = str(fx.get("id") or "")
            match = matches_by_af.get(af_id)
            if not match:
                continue
            goals = item.get("goals") or {}
            if "home_score" not in (match.manual_locked_fields or []):
                match.home_score = goals.get("home")
                match.away_score = goals.get("away")
                match.minute = (fx.get("status") or {}).get("elapsed")
                match.save(update_fields=["home_score", "away_score", "minute", "updated_at"])
            updated_matches += 1
            ev_list = item.get("events") or []
            if ev_list:
                created_events += apply_events_with_subst(match, ev_list)

    # Fetch detailed statistics ONLY for featured live matches (to preserve 100/day free quota)
    featured_live = [
        m for m in matches_by_af.values() if m.is_featured or (m.league and m.league.is_featured)
    ][:5]
    for match in featured_live:
        try:
            st_raw = provider.fetch_statistics(match.api_football_id or "")
            with transaction.atomic():
                apply_api_football_statistics(match, st_raw.get("response") or [])
        except ProviderError:
            pass

    return {
        "created": created_events,
        "updated": updated_matches,
        "pending": 0,
        "description": f"تم تحديث {updated_matches} مباراة مباشرة و {created_events} حدث بطلب live=all واحد (+إحصائيات {len(featured_live)} مباراة مميزة).",
        "samples": [],
    }
