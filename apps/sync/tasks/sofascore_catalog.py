"""Full Catalog Engine: ALL categories, Knockout Cup team extraction, Venues, Teams, Players & Checkpoints."""

from collections.abc import Callable
from contextlib import suppress
from typing import Any

from django.db import close_old_connections
from django.db.models import Count
from django.utils import timezone

from apps.leagues.models import League, Season, Standing
from apps.matches.models import Match
from apps.players.models import Player
from apps.sync.mappings.positions import map_country_iso
from apps.sync.providers.base import ProviderError
from apps.sync.providers.sofascore import SofaScoreProvider
from apps.sync.tasks.sofascore_bootstrap import (
    _ar,
    _sync_team_squad_sofascore,
    _upsert_team_full,
    discover_tournaments_dynamic,
    sync_sofascore_live_and_scheduled,
)
from apps.sync.tasks.sofascore_history import ingest_season_events
from apps.teams.models import Team, Venue


def _needs_team_detail(team: Team | None, force: bool = False) -> bool:
    if force or team is None:
        return True
    return team.venue_id is None or not (team.coach_name or "").strip() or team.founded is None


def _extract_league_teams(
    league: League,
    season: Season,
    standing_rows: list[dict[str, Any]],
) -> list[tuple[int, dict[str, Any]]]:
    """Combine ALL teams from Standings AND from Season Matches (fixes Knockout Cups with 0 standings)."""
    by_id: dict[int, dict[str, Any]] = {}
    for row in standing_rows:
        tm_raw = row.get("team") or {}
        if tm_raw.get("id"):
            by_id[int(tm_raw["id"])] = tm_raw

    match_teams = (
        Match.objects.filter(league=league, season=season)
        .select_related("home_team", "away_team")
        .only(
            "id",
            "home_team__id", "home_team__sofascore_id", "home_team__name", "home_team__name_ar",
            "away_team__id", "away_team__sofascore_id", "away_team__name", "away_team__name_ar",
        )
    )
    for m in match_teams:
        for tm in (m.home_team, m.away_team):
            if tm and tm.sofascore_id and str(tm.sofascore_id).isdigit():
                tid = int(tm.sofascore_id)
                by_id.setdefault(tid, {"id": tid, "name": tm.name})
    return list(by_id.items())


def _db_counters_line() -> str:
    return (
        f"DB -> البطولات: {League.objects.count()} | الملاعب: {Venue.objects.count()} | "
        f"الأندية: {Team.objects.count()} | اللاعبون: {Player.objects.count()} | المباريات: {Match.objects.count()}"
    )


def run_full_catalog_sync(
    *,
    force: bool = False,
    max_leagues: int = 0,
    matches_pages: int = 3,
    delay_range: tuple[float, float] = (2.5, 4.5),
    cooldown_every: int = 50,
    cooldown_seconds: float = 60.0,
    ban_wait_seconds: float = 300.0,
    log: Callable[[str], None] | None = None,
) -> dict[str, int]:
    """Run calm, resumable, ban-proof full catalog sync across ALL SofaScore categories & cups."""
    emit = log or (lambda msg: None)
    provider = SofaScoreProvider(
        calm_mode=True,
        delay_range=delay_range,
        cooldown_every=cooldown_every,
        cooldown_seconds=cooldown_seconds,
        ban_wait_seconds=ban_wait_seconds,
        on_wait=emit,
    )

    emit("🔎 اكتشاف جميع التصنيفات والبطولات والكؤوس من SofaScore (max_categories=-1)...")
    tournaments = discover_tournaments_dynamic(provider, max_categories=-1)
    if not tournaments:
        raise ProviderError("forbidden", "لم يتم اكتشاف أي بطولات من SofaScore.", "empty discovery")

    done_league_sids = (
        set()
        if force
        else set(
            League.objects.filter(last_synced_at__isnull=False)
            .exclude(sofascore_id__isnull=True)
            .values_list("sofascore_id", flat=True)
        )
    )
    pending = [ut for ut in tournaments if str(ut.get("id") or "") not in done_league_sids]
    skipped_leagues = len(tournaments) - len(pending)
    if max_leagues > 0:
        pending = pending[:max_leagues]

    emit(
        f"📋 إجمالي البطولات المكتشفة: {len(tournaments)} | مكتمل سابقاً (Checkpoint): {skipped_leagues} | "
        f"المتبقي للجلب الآن: {len(pending)}"
    )

    # Sync live & 7-day schedule first
    emit("⚡ جلب المباريات المباشرة + جدول 7 أيام أولاً...")
    c_live, u_live = sync_sofascore_live_and_scheduled(provider)
    emit(f"✔ اللايف والجدول: +{c_live} جديد · ~{u_live} محدّث | {_db_counters_line()}")

    # Preload per-team player counts for fast checkpoint skip
    team_player_counts = dict(
        Team.objects.annotate(pc=Count("players")).values_list("sofascore_id", "pc")
    )
    totals = {
        "leagues_done": 0,
        "skipped_leagues": skipped_leagues,
        "teams_synced": 0,
        "players_synced": 0,
        "matches_synced": c_live + u_live,
    }
    total_n = max(1, len(pending))

    for idx, ut in enumerate(pending, start=1):
        close_old_connections()
        tid = int(ut["id"])
        en = str(ut.get("name") or f"League {tid}")[:160]
        ar = _ar(ut)[:160]
        cat_obj = ut.get("category") or {}
        label = ar or en
        country = map_country_iso(str(cat_obj.get("alpha2") or ""))
        cat_label = (_ar(cat_obj) or str(cat_obj.get("name") or ""))[:80]
        pct = round((idx / total_n) * 100, 1)
        emit(f"\n[{idx}/{total_n} · {pct}%] 🏆 {label} (#{tid} · {country})")

        league, _ = League.objects.update_or_create(
            sofascore_id=str(tid),
            defaults={
                "name": en,
                "name_ar": ar,
                "country": country,
                "country_name": cat_label,
                "logo_url": f"/dashboard/sync/sofa-img/unique-tournament/{tid}/",
                "is_featured": idx <= 20,
                "source": League.SourceChoices.SOFASCORE,
            },
        )

        seasons: list[dict[str, Any]] = []
        with suppress(ProviderError):
            seasons = provider.fetch_tournament_seasons(tid).get("seasons") or []
        if not seasons:
            League.objects.filter(pk=league.pk).update(last_synced_at=timezone.now())
            emit(f"  ↷ لا توجد مواسم نشطة لـ {label} — تم الحفظ في Checkpoint.")
            continue

        sid = seasons[0].get("id")
        s_label = str(seasons[0].get("year") or seasons[0].get("name") or "current")[:32]
        League.objects.filter(pk=league.pk).update(sofascore_season_id=str(sid), updated_at=timezone.now())
        season, _ = Season.objects.get_or_create(league=league, label=s_label, defaults={"is_current": True})

        # 1) Standings (all groups)
        standings_raw: dict[str, Any] = {}
        with suppress(ProviderError):
            standings_raw = provider.fetch_standings(tid, sid)
        all_rows = [r for grp in (standings_raw.get("standings") or []) for r in (grp.get("rows") or [])]

        # 2) Season matches FIRST so Knockout Cups with 0 standings still yield ALL participating teams!
        c_ev, u_ev = ingest_season_events(provider, league, season, sid, include_next=True, max_pages=matches_pages)
        totals["matches_synced"] += c_ev + u_ev

        # 3) Save Standing rows for leagues that have standings
        standing_by_tid = {int(r["team"]["id"]): r for r in all_rows if (r.get("team") or {}).get("id")}

        # 4) Priority 1 (Venues + Teams) & Priority 2 (Full Players) for EVERY team in league OR cup
        league_teams = _extract_league_teams(league, season, all_rows)
        emit(f"  ⚽ مباريات الموسم: +{c_ev}/~{u_ev} | 🛡️ فرق البطولة المستخرجة: {len(league_teams)}")

        for t_idx, (tm_id, tm_fallback) in enumerate(league_teams, start=1):
            close_old_connections()
            existing_tm = Team.objects.filter(sofascore_id=str(tm_id)).first()
            need_detail = _needs_team_detail(existing_tm, force=force)
            team, _ = _upsert_team_full(provider, tm_id, tm_fallback, country, skip_detail=not need_detail)

            if tm_id in standing_by_tid:
                row = standing_by_tid[tm_id]
                Standing.objects.update_or_create(
                    season=season,
                    team=team,
                    defaults={
                        "rank": int(row.get("position") or 1),
                        "played": int(row.get("matches") or 0),
                        "won": int(row.get("wins") or 0),
                        "drawn": int(row.get("draws") or 0),
                        "lost": int(row.get("losses") or 0),
                        "goals_for": int(row.get("scoresFor") or 0),
                        "goals_against": int(row.get("scoresAgainst") or 0),
                        "goal_diff": int(row.get("scoresFor") or 0) - int(row.get("scoresAgainst") or 0),
                        "points": int(row.get("points") or 0),
                        "source": Standing.SourceChoices.SOFASCORE,
                    },
                )

            p_count = team_player_counts.get(str(tm_id), 0)
            need_squad = force or existing_tm is None or existing_tm.last_synced_at is None or p_count < 10
            if need_squad:
                c_p, u_p = _sync_team_squad_sofascore(provider, team)
                totals["players_synced"] += c_p + u_p
                team_player_counts[str(tm_id)] = p_count + c_p
            Team.objects.filter(pk=team.pk).update(last_synced_at=timezone.now())
            totals["teams_synced"] += 1

            if t_idx % 5 == 0 or t_idx == len(league_teams):
                emit(f"    ↳ فريق {t_idx}/{len(league_teams)}: {team.name_ar or team.name} | {_db_counters_line()}")

        League.objects.filter(pk=league.pk).update(last_synced_at=timezone.now())
        totals["leagues_done"] += 1
        emit(f"  ✅ اكتمل {label} وحُفظ في Checkpoint | {_db_counters_line()}")

    return totals
