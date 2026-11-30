"""Full clubs & complete squads ingestion from Football-Data.org with bulk_create, bulk_update & atomic commits."""

from collections.abc import Callable
from typing import Any

from django.db import transaction
from django.utils import timezone

from apps.core.utils.names import normalize_name
from apps.leagues.models import League
from apps.players.models import Player
from apps.sync.mappers import football_data as mapper
from apps.sync.matching.resolver import resolve_team
from apps.sync.providers.base import ProviderError
from apps.sync.providers.football_data import FootballDataProvider
from apps.sync.tasks.football_data_tasks import (
    FD_COMPETITIONS,
    _get_or_create_fd_league,
    extract_fd_season_label,
)
from apps.teams.models import Team, Venue


def run_fetch_all_teams_and_players(
    params: dict[str, Any] | None = None,
    on_progress: Callable[..., None] | None = None,
) -> dict[str, Any]:
    """Fetch ALL teams and ALL squad players across all 13 Football-Data competitions using bulk DB writes."""
    provider = FootballDataProvider()
    comps = FD_COMPETITIONS
    created_teams, updated_teams = 0, 0
    created_players, updated_players = 0, 0
    pending = 0
    samples: list[dict[str, str]] = []
    total = len(comps)

    existing_team_ids: set[str] = set(
        Team.objects.exclude(football_data_id__isnull=True).exclude(football_data_id="").values_list("football_data_id", flat=True)
    )
    existing_players_by_fd: dict[str, Player] = {
        p.football_data_id: p
        for p in Player.objects.exclude(football_data_id__isnull=True).exclude(football_data_id="")
        if p.football_data_id
    }

    for idx, (code, en, ar, country) in enumerate(comps, start=1):
        if on_progress:
            on_progress(
                int((idx - 0.6) / total * 92),
                f"جاري جلب جميع أندية ولاعبي {ar} ({idx}/{total})...",
                f"GET /competitions/{code}/teams ({ar})...",
                created_teams + created_players,
                updated_teams + updated_players,
            )
        try:
            raw = provider.fetch_teams(code)
        except ProviderError as exc:
            if exc.code in ("not_found", "plan_restricted"):
                continue
            raise
        season_label = extract_fd_season_label(raw)
        comp_meta = raw.get("competition") or {}
        mapped = mapper.map_teams_and_squads(raw, default_country=country)

        league_teams_n = 0
        league_players_n = 0
        new_players_batch: list[Player] = []
        update_players_map: dict[int, Player] = {}
        now = timezone.now()

        with transaction.atomic():
            _get_or_create_fd_league(code, en, ar, country, season_label=season_label)
            if comp_meta.get("emblem"):
                League.objects.filter(football_data_id=code).update(logo_url=comp_meta["emblem"])

            for team_dto, meta, squad_dtos in mapped:
                existed = team_dto.external_id in existing_team_ids
                team, pend = resolve_team(team_dto)
                if pend or not team:
                    pending += 1
                    continue
                existing_team_ids.add(team_dto.external_id)
                changed = False
                if team_dto.venue_name and not team.venue_id:
                    venue, _ = Venue.objects.get_or_create(
                        name=team_dto.venue_name, defaults={"country": team_dto.country}
                    )
                    team.venue = venue
                    changed = True
                if meta["coach_name"] and not team.coach_name:
                    team.coach_name = meta["coach_name"]
                    changed = True
                if meta["founded"] and not team.founded:
                    team.founded = meta["founded"]
                    changed = True
                if changed:
                    team.save(update_fields=["venue", "coach_name", "founded", "updated_at"])

                league_teams_n += 1
                if existed:
                    updated_teams += 1
                else:
                    created_teams += 1

                if len(samples) < 20:
                    samples.append({
                        "type": f"نادٍ + قائمة ({code})",
                        "title": team.name,
                        "meta": f"{ar} · 👥 {len(squad_dtos)} لاعب · 🏟️ {team_dto.venue_name or '—'}",
                    })

                for pdto in squad_dtos:
                    league_players_n += 1
                    existing_p = existing_players_by_fd.get(pdto.external_id)
                    if existing_p:
                        if existing_p.pk:
                            dirty = False
                            if existing_p.team_id != team.pk:
                                existing_p.team = team
                                dirty = True
                            if pdto.position_detail and not existing_p.position_detail:
                                existing_p.position_detail = pdto.position_detail
                                dirty = True
                            if pdto.raw_api_data:
                                merged = {**(existing_p.raw_api_data or {}), **pdto.raw_api_data}
                                if merged != (existing_p.raw_api_data or {}):
                                    existing_p.raw_api_data = merged
                                    dirty = True
                            if dirty:
                                existing_p.updated_at = now
                                update_players_map[existing_p.pk] = existing_p
                        updated_players += 1
                    else:
                        p_obj = Player(
                            name=pdto.name,
                            normalized_name=normalize_name(pdto.name),
                            team=team,
                            position=pdto.position,
                            position_detail=pdto.position_detail,
                            nationality=pdto.nationality,
                            birth_date=pdto.birth_date,
                            raw_api_data=pdto.raw_api_data,
                            source="football_data",
                            football_data_id=pdto.external_id,
                        )
                        new_players_batch.append(p_obj)
                        existing_players_by_fd[pdto.external_id] = p_obj
                        created_players += 1

            if new_players_batch:
                Player.objects.bulk_create(new_players_batch, ignore_conflicts=True, batch_size=250)
            if update_players_map:
                Player.objects.bulk_update(
                    list(update_players_map.values()),
                    ["team", "position_detail", "raw_api_data", "updated_at"],
                    batch_size=250,
                )

        if on_progress:
            on_progress(
                int(idx / total * 96),
                f"تم حفظ {ar}: {league_teams_n} نادٍ و {league_players_n} لاعب ({idx}/{total})",
                f"✔ {ar} ({code}): {league_teams_n} نادٍ + {league_players_n} لاعب (bulk_update: {len(update_players_map)})",
                created_teams + created_players,
                updated_teams + updated_players,
            )

    return {
        "created": created_teams + created_players,
        "updated": updated_teams + updated_players,
        "pending": pending,
        "description": (
            f"تم جلب جميع الأندية ({created_teams + updated_teams} نادٍ) وجميع قوائم اللاعبين الكاملة "
            f"({created_players + updated_players} لاعب) عبر {total} بطولة من Football-Data.org!"
        ),
        "samples": samples,
    }
