"""Real ingestion tasks for Sportmonks v3 with dynamic today date, in-memory lookups & atomic commits."""

from collections.abc import Callable
from typing import Any

from django.db import transaction
from django.utils import timezone

from apps.leagues.models import League
from apps.matches.models import Match
from apps.sync.mappers import sportmonks as mapper
from apps.sync.matching.resolver import resolve_match
from apps.sync.models import ProviderConfig, ProviderCoverage
from apps.sync.providers.base import ProviderError
from apps.sync.providers.sportmonks import SportmonksProvider


def run_fetch_plan_data(
    params: dict[str, Any] | None = None,
    on_progress: Callable[..., None] | None = None,
) -> dict[str, Any]:
    provider = SportmonksProvider()
    created, updated, pending = 0, 0, 0
    samples: list[dict[str, str]] = []

    if on_progress:
        on_progress(20, "جاري اكتشاف الدوريات المتاحة في خطة Sportmonks...", "GET /v3/football/leagues")

    raw_leagues = provider.fetch_leagues()
    league_rows = raw_leagues.get("data") or []
    coverage_list: list[dict[str, str]] = []

    leagues_by_sm: dict[str, League] = {
        lg.sportmonks_id: lg
        for lg in League.objects.exclude(sportmonks_id__isnull=True).exclude(sportmonks_id="")
        if lg.sportmonks_id
    }

    with transaction.atomic():
        for lg in league_rows:
            ext_id = str(lg.get("id", ""))
            if not ext_id:
                continue
            name = lg.get("name", f"League {ext_id}")
            coverage_list.append({"external_league_id": ext_id, "league_name": name, "country": ""})
            ProviderCoverage.objects.update_or_create(
                provider="sportmonks", external_league_id=ext_id, defaults={"league_name": name}
            )
            obj = leagues_by_sm.get(ext_id)
            is_new = obj is None
            if is_new:
                obj = League.objects.create(
                    sportmonks_id=ext_id, name=name, logo_url=lg.get("image_path") or "", source="sportmonks"
                )
                leagues_by_sm[ext_id] = obj
            elif lg.get("image_path") and not obj.logo_url:
                obj.logo_url = lg["image_path"]
                obj.save(update_fields=["logo_url", "updated_at"])
            created, updated = (created + 1, updated) if is_new else (created, updated + 1)
            samples.append({"type": "دوري (Sportmonks)", "title": obj.name, "meta": f"ID: {ext_id} · ضمن تغطية خطتك"})

        ProviderConfig.objects.filter(provider="sportmonks").update(
            coverage_leagues=coverage_list,
            last_health_ok=True,
            last_health_message=f"متصل · {len(coverage_list)} دوري متاح في خطتك ✔",
            last_checked_at=timezone.now(),
        )

    if on_progress:
        on_progress(60, f"تم حفظ {len(coverage_list)} دوريات — جاري جلب مباريات اليوم...", f"✔ حفظ {len(coverage_list)} دوريات من Sportmonks", created, updated)

    fx_note = ""
    try:
        date_str = (params or {}).get("date") or timezone.now().date().isoformat()
        raw_fx = provider.fetch_fixtures_by_date(date_str)
        existing_match_ids: set[str] = set(
            Match.objects.exclude(sportmonks_id__isnull=True).exclude(sportmonks_id="").values_list("sportmonks_id", flat=True)
        )
        with transaction.atomic():
            for dto in mapper.map_fixtures(raw_fx):
                league = leagues_by_sm.get(dto.league_external_id)
                if not league:
                    league, _ = League.objects.get_or_create(
                        sportmonks_id=dto.league_external_id,
                        defaults={"name": f"Sportmonks League {dto.league_external_id}", "source": "sportmonks"},
                    )
                    leagues_by_sm[dto.league_external_id] = league
                existed = dto.external_id in existing_match_ids
                match, pend = resolve_match(dto, league)
                if pend:
                    pending += 1
                    continue
                if match:
                    existing_match_ids.add(dto.external_id)
                    created, updated = (created, updated + 1) if existed else (created + 1, updated)
                    if len(samples) < 15:
                        sc = f"{match.home_score} - {match.away_score}" if match.home_score is not None else "VS"
                        samples.append({"type": "مباراة (Sportmonks)", "title": f"{match.home_team} {sc} {match.away_team}", "meta": league.name})
    except ProviderError as exc:
        fx_note = f" (ملاحظة المباريات: {exc.ui_message})"

    return {
        "created": created,
        "updated": updated,
        "pending": pending,
        "description": f"تم جلب {len(coverage_list)} دوريات حقيقية من تغطية خطتك في Sportmonks{fx_note}.",
        "samples": samples,
    }
