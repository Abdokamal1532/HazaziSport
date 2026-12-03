"""Prioritized 3-Stage Pro Catalog Sync (Senior -> Youth -> Women) with English Termux-friendly logs."""

from __future__ import annotations

from collections.abc import Callable
from contextlib import suppress
from typing import Any

from django.db import close_old_connections
from django.db.models import Count
from django.utils import timezone

from apps.leagues.models import League, Season, Standing
from apps.leagues.models.league import classify_league_category
from apps.matches.models import Match
from apps.players.models import Player
from apps.sync.mappings.positions import map_country_iso
from apps.sync.providers.base import ProviderError
from apps.sync.providers.sofascore import SofaScoreProvider
from apps.sync.tasks.sofascore_bootstrap import (
    _ar,
    _sync_team_squad_sofascore,
    _upsert_team_full,
    sync_sofascore_live_and_scheduled,
)
from apps.sync.tasks.sofascore_catalog import _extract_league_teams, _needs_team_detail
from apps.sync.tasks.sofascore_history import ingest_season_events
from apps.sync.tasks.sofascore_team_extra import (
    enrich_top_players_batch,
    load_or_discover_tournaments,
    sync_team_extras_sofascore,
)
from apps.teams.models import Team, Venue

_ARAB_ISO = {"EG", "SA", "MA", "TN", "DZ", "AE", "QA", "KW", "JO", "IQ", "OM", "BH", "LB", "LY", "SD", "SY", "YE", "PS"}
_BIG5_ISO = {"EN", "GB", "ES", "DE", "IT", "FR"}
_CONTINENT_RANK = {1468: 1, 1465: 2, 1470: 3, 1467: 4, 1466: 5, 1469: 6, 1471: 7}
_NOISE_WORDS = ("esports", "e-sports", "virtual", "simulated reality", " srl", "futsal", "beach soccer")


def _db_line_en() -> str:
    return (
        f"DB -> Leagues: {League.objects.count()} | Venues: {Venue.objects.count()} | "
        f"Teams: {Team.objects.count()} | Players: {Player.objects.count()} | Matches: {Match.objects.count()}"
    )


def _classify_stage_and_priority(ut: dict[str, Any]) -> tuple[str, tuple[int, int]] | None:
    """Return (stage, sort_key) where stage in {'senior','youth','women'}, or None for noise."""
    en = str(ut.get("name") or "")
    ar = _ar(ut)
    if any(w in f"{en} {ar}".lower() for w in _NOISE_WORDS):
        return None
    cat_kind = classify_league_category(en, ar)
    stage = "women" if cat_kind == "women" else ("youth" if cat_kind == "youth" else "senior")
    users = int(ut.get("userCount") or 0)
    cat_obj = ut.get("category") or {}
    cat_id = int(cat_obj.get("id") or 0)
    iso = map_country_iso(str(cat_obj.get("alpha2") or ""))

    if stage == "senior":
        if iso in _ARAB_ISO:
            tier_rank = 0
        elif cat_id in _CONTINENT_RANK:
            tier_rank = _CONTINENT_RANK[cat_id]
        elif iso in _BIG5_ISO:
            tier_rank = 8
        else:
            tier_rank = 9
    else:
        tier_rank = 0 if iso in _ARAB_ISO else (1 if cat_id in _CONTINENT_RANK else 2)
    return stage, (tier_rank, -users)


def run_pro_catalog_sync(
    *,
    min_users: int = 500,
    stage_filter: str = "all",
    enrich_top_players: int = 500,
    force: bool = False,
    max_leagues: int = 0,
    matches_pages: int = 3,
    delay_range: tuple[float, float] = (1.5, 2.5),
    cooldown_every: int = 80,
    cooldown_seconds: float = 45.0,
    ban_wait_seconds: float = 300.0,
    log: Callable[[str], None] | None = None,
) -> dict[str, int]:
    """Run prioritized 3-stage catalog sync (Senior -> Youth -> Women) with clean English live logs."""
    emit = log or (lambda msg: None)
    provider = SofaScoreProvider(
        calm_mode=True, delay_range=delay_range, cooldown_every=cooldown_every,
        cooldown_seconds=cooldown_seconds, ban_wait_seconds=ban_wait_seconds, on_wait=emit,
    )

    emit(f"[DISCOVER] Scanning SofaScore tournaments (min_users >= {min_users})...")
    raw_tournaments = load_or_discover_tournaments(provider, emit)
    if not raw_tournaments:
        raise ProviderError("forbidden", "No tournaments discovered from SofaScore.", "empty discovery")

    done_sids = (
        set()
        if force
        else set(
            League.objects.filter(last_synced_at__isnull=False)
            .exclude(sofascore_id__isnull=True)
            .values_list("sofascore_id", flat=True)
        )
    )

    buckets: dict[str, list[tuple[tuple[int, int], dict[str, Any]]]] = {"senior": [], "youth": [], "women": []}
    skipped_low = 0
    for ut in raw_tournaments:
        if int(ut.get("userCount") or 0) < min_users:
            skipped_low += 1
            continue
        parsed = _classify_stage_and_priority(ut)
        if not parsed:
            continue
        st, sort_key = parsed
        if stage_filter != "all" and st != stage_filter:
            continue
        buckets[st].append((sort_key, ut))

    ordered: list[tuple[str, dict[str, Any]]] = []
    for st in ("senior", "youth", "women"):
        buckets[st].sort(key=lambda pair: pair[0])
        for _, ut in buckets[st]:
            if str(ut.get("id") or "") not in done_sids:
                ordered.append((st, ut))

    if max_leagues > 0:
        ordered = ordered[:max_leagues]

    emit(
        f"[PLAN] Total discovered: {len(raw_tournaments)} | Filtered (< {min_users} users): {skipped_low}\n"
        f"       Qualified -> Senior: {len(buckets['senior'])} | Youth: {len(buckets['youth'])} | Women: {len(buckets['women'])}\n"
        f"       Remaining after DB Checkpoint: {len(ordered)} tournaments"
    )

    close_old_connections()
    emit("[LIVE] Syncing live matches + 7-day schedule first...")
    c_live, u_live = sync_sofascore_live_and_scheduled(provider)
    emit(f"[LIVE] Done: +{c_live} new / ~{u_live} updated | {_db_line_en()}")

    team_player_counts = dict(Team.objects.annotate(pc=Count("players")).values_list("sofascore_id", "pc"))
    totals = {"leagues_done": 0, "teams_synced": 0, "players_synced": 0, "matches_synced": c_live + u_live}
    current_stage = ""
    total_n = max(1, len(ordered))

    for idx, (st, ut) in enumerate(ordered, start=1):
        close_old_connections()
        if st != current_stage:
            current_stage = st
            emit(f"\n============================================================\n[STAGE] Starting {st.upper()} tournaments\n============================================================")

        tid = int(ut["id"])
        users = int(ut.get("userCount") or 0)
        en = str(ut.get("name") or f"League {tid}")[:160]
        ar = _ar(ut)[:160]
        cat_obj = ut.get("category") or {}
        country = map_country_iso(str(cat_obj.get("alpha2") or ""))
        cat_en = str(cat_obj.get("name") or country or "INTL")[:40]
        cat_label = (_ar(cat_obj) or cat_en)[:80]
        pct = round((idx / total_n) * 100, 1)
        emit(f"\n[{idx}/{total_n} · {pct}% · {st.upper()}] League: {en} (#{tid} · {country or cat_en} · {users:,} users)")

        league, _ = League.objects.update_or_create(
            sofascore_id=str(tid),
            defaults={
                "name": en, "name_ar": ar, "country": country, "country_name": cat_label,
                "category": classify_league_category(en, ar),
                "logo_url": f"/dashboard/sync/sofa-img/unique-tournament/{tid}/",
                "is_featured": users >= 50000,
                "source": League.SourceChoices.SOFASCORE,
            },
        )

        seasons: list[dict[str, Any]] = []
        with suppress(ProviderError):
            seasons = provider.fetch_tournament_seasons(tid).get("seasons") or []
        if not seasons:
            League.objects.filter(pk=league.pk).update(last_synced_at=timezone.now())
            emit(f"  [SKIP] No active seasons for {en} -> saved in Checkpoint.")
            continue

        sid = seasons[0].get("id")
        s_label = str(seasons[0].get("year") or seasons[0].get("name") or "current")[:32]
        League.objects.filter(pk=league.pk).update(sofascore_season_id=str(sid), updated_at=timezone.now())
        season, _ = Season.objects.get_or_create(league=league, label=s_label, defaults={"is_current": True})

        standings_raw: dict[str, Any] = {}
        with suppress(ProviderError):
            standings_raw = provider.fetch_standings(tid, sid)
        all_rows = [r for grp in (standings_raw.get("standings") or []) for r in (grp.get("rows") or [])]

        c_ev, u_ev = ingest_season_events(provider, league, season, sid, include_next=True, max_pages=matches_pages)
        totals["matches_synced"] += c_ev + u_ev
        standing_by_tid = {int(r["team"]["id"]): r for r in all_rows if (r.get("team") or {}).get("id")}
        league_teams = _extract_league_teams(league, season, all_rows)
        emit(f"  [SEASON {s_label}] Matches: +{c_ev} new / ~{u_ev} upd | Teams: {len(league_teams)} | Standings: {len(all_rows)}")

        for t_idx, (tm_id, tm_fallback) in enumerate(league_teams, start=1):
            close_old_connections()
            try:
                existing_tm = Team.objects.filter(sofascore_id=str(tm_id)).first()
                need_detail = _needs_team_detail(existing_tm, force=force)
                team, _ = _upsert_team_full(provider, tm_id, tm_fallback, country, skip_detail=not need_detail)

                if tm_id in standing_by_tid:
                    row = standing_by_tid[tm_id]
                    Standing.objects.update_or_create(
                        season=season, team=team,
                        defaults={
                            "rank": int(row.get("position") or 1), "played": int(row.get("matches") or 0),
                            "won": int(row.get("wins") or 0), "drawn": int(row.get("draws") or 0),
                            "lost": int(row.get("losses") or 0), "goals_for": int(row.get("scoresFor") or 0),
                            "goals_against": int(row.get("scoresAgainst") or 0),
                            "goal_diff": int(row.get("scoresFor") or 0) - int(row.get("scoresAgainst") or 0),
                            "points": int(row.get("points") or 0), "source": Standing.SourceChoices.SOFASCORE,
                        },
                    )

                p_count = team_player_counts.get(str(tm_id), 0)
                need_squad = force or existing_tm is None or existing_tm.last_synced_at is None or p_count < 10
                c_p, u_p = 0, 0
                if need_squad:
                    c_p, u_p = _sync_team_squad_sofascore(provider, team)
                    totals["players_synced"] += c_p + u_p
                    team_player_counts[str(tm_id)] = p_count + c_p
                sync_team_extras_sofascore(provider, team, force=force)
                Team.objects.filter(pk=team.pk).update(last_synced_at=timezone.now())
                totals["teams_synced"] += 1

                sample_names = list(Player.objects.filter(team=team).order_by("-user_count").values_list("name", flat=True)[:8])
                p_str = f"\n       Players ({len(sample_names)}+): {', '.join(sample_names)}" if sample_names else ""
                v_str = f" | Venue: {team.venue.name}" if team.venue_id and team.venue else ""
                c_str = f" | Coach: {team.coach_name}" if team.coach_name else ""
                ex = (team.raw_api_data or {}).get("club_extras") or {}
                t_str = f" | Transfers: +{len(ex.get('transfers_in', []))}/-{len(ex.get('transfers_out', []))}" if ex else ""
                emit(f"    -> Team {t_idx}/{len(league_teams)}: {team.name}{v_str}{c_str} | Squad +{c_p}/~{u_p}{t_str}{p_str}")
            except Exception as exc:
                close_old_connections()
                emit(f"    -> [WARN] Team {t_idx}/{len(league_teams)} (#{tm_id}) skipped error: {exc}")
        League.objects.filter(pk=league.pk).update(last_synced_at=timezone.now())
        totals["leagues_done"] += 1
        emit(f"  [DONE] {en} saved in Checkpoint | {_db_line_en()}")
    if enrich_top_players > 0:
        totals["top_players_enriched"] = enrich_top_players_batch(enrich_top_players, log=emit)
    return totals
