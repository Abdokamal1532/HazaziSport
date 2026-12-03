"""Cached data loader for Phase 3 Public Match Detail Page (Lineups, Events, Stats, H2H, Standings, News)."""

from typing import Any

from django.core.cache import cache
from django.db.models import Prefetch, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone

from apps.editorial.models import Article
from apps.leagues.models import Standing
from apps.matches.models import Lineup, LineupChange, LineupPlayer, Match, MatchEvent
from apps.portal.on_demand import match_needs_enrich


def _normalize_stats(raw_stats: Any) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    if not isinstance(raw_stats, list):
        return rows
    for item in raw_stats[:24]:
        if not isinstance(item, dict):
            continue
        label = item.get("name") or item.get("label") or item.get("type") or ""
        h_raw = item.get("home") if "home" in item else item.get("homeValue", "")
        a_raw = item.get("away") if "away" in item else item.get("awayValue", "")
        if not label:
            continue
        try:
            h_num = float(str(h_raw).replace("%", "").strip() or 0)
            a_num = float(str(a_raw).replace("%", "").strip() or 0)
        except ValueError:
            h_num, a_num = 0.0, 0.0
        total = h_num + a_num
        h_pct = round((h_num / total) * 100) if total > 0 else 50
        rows.append({
            "label": label,
            "home": h_raw,
            "away": a_raw,
            "home_pct": h_pct,
            "away_pct": 100 - h_pct,
        })
    return rows


def _build_h2h(match: Match) -> dict[str, Any]:
    h_id, a_id = match.home_team_id, match.away_team_id
    rows = list(
        Match.objects.filter(
            Q(home_team_id=h_id, away_team_id=a_id) | Q(home_team_id=a_id, away_team_id=h_id),
            status=Match.StatusChoices.FINISHED,
        )
        .exclude(pk=match.pk)
        .order_by("-kickoff_at")
        .values(
            "id", "kickoff_at", "home_team_id", "away_team_id", "home_score", "away_score",
            "home_team__name_ar", "home_team__name", "away_team__name_ar", "away_team__name",
            "league__name_ar", "league__name",
        )[:10]
    )
    home_wins = away_wins = draws = 0
    for r in rows:
        hs, aws = r["home_score"] or 0, r["away_score"] or 0
        if hs == aws:
            draws += 1
        elif (r["home_team_id"] == h_id and hs > aws) or (r["away_team_id"] == h_id and aws > hs):
            home_wins += 1
        else:
            away_wins += 1
    return {"matches": rows, "home_wins": home_wins, "away_wins": away_wins, "draws": draws, "total": len(rows)}


_POS_RANK = {"G": 0, "GK": 0, "D": 1, "DF": 1, "M": 2, "MF": 2, "F": 3, "FW": 3}


def _build_pitch_lines(starters: list, formation: str = "") -> list[list]:
    """Arrange 11 starters into tactical lines [GK, DF, MF, (AM), FW] for a real football pitch."""
    if not starters:
        return []
    # 1. Prefer real provider grid_row/grid_col coordinates if available
    if all(p.grid_row is not None for p in starters):
        by_row: dict[int, list] = {}
        for p in starters:
            by_row.setdefault(p.grid_row, []).append(p)
        return [sorted(by_row[r], key=lambda x: (x.grid_col or 0, x.shirt_number or 0)) for r in sorted(by_row)]

    # 2. Sort players GK -> DF -> MF -> FW
    ordered = sorted(
        starters,
        key=lambda p: (_POS_RANK.get((p.position or "").upper()[:2], _POS_RANK.get((p.position or "").upper()[:1], 2)), p.shirt_number or 99),
    )

    # 3. Parse formation string like "4-2-3-1" or "4-3-3"
    nums = [int(x) for x in (formation or "").split("-") if x.strip().isdigit()]
    if nums and (1 + sum(nums) == len(ordered)):
        lines: list[list] = [[ordered[0]]]
        idx = 1
        for count in nums:
            lines.append(ordered[idx : idx + count])
            idx += count
        return lines

    # 4. Fallback: group cleanly by position (GK, DF, MF, FW)
    buckets: dict[int, list] = {0: [], 1: [], 2: [], 3: []}
    for p in ordered:
        rk = _POS_RANK.get((p.position or "").upper()[:2], _POS_RANK.get((p.position or "").upper()[:1], 2))
        buckets[rk].append(p)
    return [buckets[k] for k in (0, 1, 2, 3) if buckets[k]]


def get_match_detail_data(match_id: int) -> dict[str, Any]:
    cache_key = f"portal:match_detail_v2:{match_id}"
    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    match = get_object_or_404(
        Match.objects.select_related("league", "season", "home_team", "away_team", "venue").only(
            "id", "sofascore_id", "status", "kickoff_at", "minute", "clock_display",
            "home_score", "away_score", "has_lineups", "stats", "round", "referee", "is_hidden",
            "league__id", "league__name", "league__name_ar", "league__slug", "league__logo_url",
            "season__id", "season__label",
            "home_team__id", "home_team__name", "home_team__name_ar", "home_team__logo_url", "home_team__colors",
            "away_team__id", "away_team__name", "away_team__name_ar", "away_team__logo_url", "away_team__colors",
            "venue__id", "venue__name", "venue__city", "venue__country", "venue__capacity",
        ),
        pk=match_id,
        is_hidden=False,
    )

    events = list(
        MatchEvent.objects.filter(match_id=match.pk)
        .select_related("player", "related_player", "team")
        .only(
            "id", "match_id", "minute", "extra_minute", "type", "detail", "team_id",
            "player__id", "player__name", "player__name_ar",
            "related_player__id", "related_player__name", "related_player__name_ar",
            "team__id", "team__name", "team__name_ar",
        )
        .order_by("minute", "extra_minute", "id")
    )

    lp_qs = LineupPlayer.objects.select_related("player").only(
        "id", "lineup_id", "role", "position", "shirt_number", "grid_row", "grid_col",
        "rating", "subbed_out_minute", "subbed_in_minute",
        "player__id", "player__name", "player__name_ar", "player__thumb",
    )
    lineups = list(
        Lineup.objects.filter(match_id=match.pk)
        .select_related("team")
        .only("id", "match_id", "team_id", "formation", "coach_name", "team__id", "team__name", "team__name_ar")
        .prefetch_related(Prefetch("players", queryset=lp_qs))
    )
    home_lineup = next((lu for lu in lineups if lu.team_id == match.home_team_id), None)
    away_lineup = next((lu for lu in lineups if lu.team_id == match.away_team_id), None)

    def _split_players(lu: Lineup | None) -> tuple[list, list]:
        if not lu:
            return [], []
        all_p = list(lu.players.all())
        return [p for p in all_p if p.role == "starter"], [p for p in all_p if p.role == "bench"]

    home_starters, home_bench = _split_players(home_lineup)
    away_starters, away_bench = _split_players(away_lineup)
    home_pitch_lines = _build_pitch_lines(home_starters, home_lineup.formation if home_lineup else "")
    away_pitch_lines = _build_pitch_lines(away_starters, away_lineup.formation if away_lineup else "")

    lineup_changes = list(
        LineupChange.objects.filter(match_id=match.pk).select_related("team").order_by("minute", "detected_at")[:30]
    )

    standings = (
        list(
            Standing.objects.filter(season_id=match.season_id)
            .select_related("team")
            .only("id", "rank", "played", "won", "drawn", "lost", "goal_diff", "points", "team__id", "team__name", "team__name_ar")
            .order_by("rank")[:24]
        )
        if match.season_id
        else []
    )

    now = timezone.now()
    related_news = list(
        Article.objects.filter(status=Article.StatusChoices.PUBLISHED)
        .filter(Q(published_at__isnull=True) | Q(published_at__lte=now))
        .filter(
            Q(match_id=match.pk)
            | Q(matches__id=match.pk)
            | Q(team_id__in=[match.home_team_id, match.away_team_id])
            | Q(teams__id__in=[match.home_team_id, match.away_team_id])
            | Q(league_id=match.league_id)
            | Q(leagues__id=match.league_id)
        )
        .select_related("cover_media")
        .only("id", "title", "slug", "excerpt", "category", "reading_time_minutes", "views_count", "cover_image", "cover_image_url", "cover_media__file")
        .distinct()
        .order_by("-published_at", "-created_at")[:6]
    )

    data = {
        "match": match,
        "events": events,
        "home_lineup": home_lineup,
        "away_lineup": away_lineup,
        "home_starters": home_starters,
        "home_bench": home_bench,
        "away_starters": away_starters,
        "away_bench": away_bench,
        "home_pitch_lines": home_pitch_lines,
        "away_pitch_lines": away_pitch_lines,
        "lineup_changes": lineup_changes,
        "stats_rows": _normalize_stats(match.stats),
        "standings": standings,
        "h2h": _build_h2h(match),
        "related_news": related_news,
        "needs_enrich": match_needs_enrich(match),
    }
    ttl = 300 if match.status == Match.StatusChoices.FINISHED else 20
    cache.set(cache_key, data, ttl)
    return data
