"""Real ingestion tasks for TheSportsDB with league creation, rate-limit pacing & live progress."""

from collections.abc import Callable
from typing import Any

from apps.leagues.models import League
from apps.players.models import Player
from apps.sync.mappers import thesportsdb as mapper
from apps.sync.matching.resolver import resolve_player, resolve_team
from apps.sync.providers.base import ProviderError
from apps.sync.providers.thesportsdb import TheSportsDBProvider
from apps.teams.models import Team, Venue

DEFAULT_TSDB_LEAGUES = [
    ("Saudi Pro League", "دوري روشن السعودي", "SA"),
    ("Egyptian Premier League", "الدوري المصري الممتاز", "EG"),
    ("English Premier League", "الدوري الإنجليزي الممتاز", "GB"),
    ("Spanish La Liga", "الدوري الإسباني", "ES"),
    ("Italian Serie A", "الدوري الإيطالي", "IT"),
    ("German Bundesliga", "الدوري الألماني", "DE"),
    ("French Ligue 1", "الدوري الفرنسي", "FR"),
    ("UEFA Champions League", "دوري أبطال أوروبا", "EU"),
]


def run_fetch_teams(
    params: dict[str, Any] | None = None,
    on_progress: Callable[..., None] | None = None,
) -> dict[str, Any]:
    """Fetch real leagues, clubs & venues from TheSportsDB with polite 2.2s pacing."""
    provider = TheSportsDBProvider()
    raw_leagues = (params or {}).get("leagues")
    if raw_leagues:
        leagues = [(lg, lg, "") if isinstance(lg, str) else tuple(lg) for lg in raw_leagues]
    else:
        leagues = DEFAULT_TSDB_LEAGUES
    created, updated, pending = 0, 0, 0
    samples: list[dict[str, str]] = []
    total = len(leagues)

    for idx, (lg_name, lg_ar, lg_country) in enumerate(leagues, start=1):
        pct = int((idx - 0.5) / total * 90)
        if on_progress:
            on_progress(pct, f"جاري جلب دوري وأندية {lg_ar} ({idx}/{total})...", f"طلب أندية الدوري: {lg_name}")
        if not League.objects.filter(name__iexact=lg_name).exists():
            League.objects.create(
                name=lg_name, name_ar=lg_ar, country=lg_country, source="thesportsdb", is_featured=True
            )
        raw = provider.fetch_teams_by_league(lg_name)
        dtos = mapper.map_teams(raw)
        for dto in dtos:
            existed = Team.objects.filter(thesportsdb_id=dto.external_id).exists()
            team, pend = resolve_team(dto)
            if pend:
                pending += 1
                continue
            if team:
                if dto.venue_name and not team.venue_id:
                    venue, _ = Venue.objects.get_or_create(
                        name=dto.venue_name, defaults={"country": dto.country}
                    )
                    team.venue = venue
                    team.save(update_fields=["venue", "updated_at"])
                if existed:
                    updated += 1
                else:
                    created += 1
                if len(samples) < 20:
                    samples.append({
                        "type": "فريق (TheSportsDB)",
                        "title": team.name,
                        "meta": f"{team.country or '—'} · 🏟️ {dto.venue_name or '—'} · {lg_ar}",
                    })
        if on_progress:
            on_progress(
                int(idx / total * 95),
                f"تم حفظ أندية {lg_ar} ({idx}/{total})",
                f"✔ {lg_ar}: {len(dtos)} نادٍ",
                created,
                updated,
            )

    return {
        "created": created,
        "updated": updated,
        "pending": pending,
        "description": (
            f"تم جلب {created + updated} نادٍ وملاعبهم من TheSportsDB عبر {total} دوريات عربية وأوروبية "
            "(المفتاح المجاني 123 في TheSportsDB يُرجع 10 أندية/دوري كحد أقصى؛ "
            "لجلب كل الأندية واللاعبين بالكامل استخدم مهمة Football-Data.org)."
        ),
        "samples": samples,
    }


def run_fetch_players(
    params: dict[str, Any] | None = None,
    on_progress: Callable[..., None] | None = None,
) -> dict[str, Any]:
    """Fetch real players & cutout photos from TheSportsDB with rate-limit resilience."""
    provider = TheSportsDBProvider()
    qs = Team.objects.exclude(thesportsdb_id__isnull=True).exclude(thesportsdb_id="").order_by("name")
    limit_teams = (params or {}).get("limit_teams")
    teams = list(qs[: int(limit_teams)]) if limit_teams else list(qs)

    if not teams:
        if on_progress:
            on_progress(
                5,
                "لا توجد أندية مربوطة بعد — جاري جلب الأندية أولاً...",
                "لم توجد أندية TheSportsDB في القاعدة؛ جاري جلب أندية الدوريات أولاً...",
            )
        run_fetch_teams(None, on_progress=None)
        teams = list(Team.objects.exclude(thesportsdb_id__isnull=True).exclude(thesportsdb_id="").order_by("name"))

    created, updated, pending, skipped_429 = 0, 0, 0, 0
    samples: list[dict[str, str]] = []
    total = max(1, len(teams))

    for idx, team in enumerate(teams, start=1):
        if on_progress:
            on_progress(
                int((idx - 0.5) / total * 92),
                f"جاري جلب لاعبي نادي {team.name} ({idx}/{total})...",
                f"طلب قائمة لاعبي {team.name} ({idx}/{total})...",
                created,
                updated,
            )
        try:
            raw = provider.fetch_players_by_team(team.thesportsdb_id or "")
        except ProviderError as exc:
            if exc.code == "rate_limited":
                skipped_429 += 1
                if on_progress:
                    on_progress(
                        int(idx / total * 92),
                        f"تجاوز حد الطلبات عند {team.name} — تخطي مؤقت...",
                        f"⚠ تخطي {team.name} بسبب حد طلبات TheSportsDB المجاني (429)",
                        created,
                        updated,
                    )
                if skipped_429 >= 3:
                    break
                continue
            raise
        dtos = mapper.map_players(raw)
        for dto in dtos:
            existed = Player.objects.filter(thesportsdb_id=dto.external_id).exists()
            player, pend = resolve_player(dto, team=team)
            if pend:
                pending += 1
                continue
            if player:
                if existed:
                    updated += 1
                else:
                    created += 1
                if len(samples) < 20:
                    samples.append({
                        "type": "لاعب (TheSportsDB)",
                        "title": player.name,
                        "meta": f"{team.name} · {player.position} · #{player.shirt_number or '-'} · {player.nationality or '—'}",
                    })
        if on_progress:
            on_progress(
                int(idx / total * 96),
                f"اكتمل جلب لاعبي {team.name} ({idx}/{total})",
                f"✔ {team.name}: {len(dtos)} لاعب",
                created,
                updated,
            )

    note = f" (تم تخطي {skipped_429} أندية بسبب حد الطلبات المجاني 429)." if skipped_429 else ""
    return {
        "created": created,
        "updated": updated,
        "pending": pending,
        "description": f"تم جلب {created + updated} لاعب حقيقي بصورهم من TheSportsDB.{note}",
        "samples": samples,
    }
