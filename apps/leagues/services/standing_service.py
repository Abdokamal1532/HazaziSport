"""Write services for leagues and standings (including fallback rebuild from matches)."""

from collections import defaultdict
from typing import Any

from django.db import transaction

from apps.leagues.models import League, Season, Standing


@transaction.atomic
def toggle_league_active(league: League, user: Any = None) -> League:
    league.is_active = not league.is_active
    if user and user.is_authenticated:
        league.updated_by = user
    league.save(update_fields=["is_active", "updated_by", "updated_at"])
    return league


@transaction.atomic
def manual_update_standing(
    standing: Standing, points: int, goal_diff: int, reason: str, user: Any = None
) -> Standing:
    """Manually adjust a standing row with a required reason and re-rank the season."""
    standing.points = max(0, points)
    standing.goal_diff = goal_diff
    standing.manual_edit_reason = reason.strip()
    standing.is_manual = True
    standing.manual_locked_fields = sorted(set(standing.manual_locked_fields or []) | {"points", "goal_diff"})
    if user and user.is_authenticated:
        standing.updated_by = user
    standing.save()
    rerank_season(standing.season)
    return standing


@transaction.atomic
def rerank_season(season: Season) -> None:
    rows = list(Standing.objects.filter(season=season).order_by("-points", "-goal_diff", "-goals_for"))
    total = len(rows)
    for idx, row in enumerate(rows, start=1):
        row.rank = idx
        row.zone = (
            Standing.ZoneChoices.UCL if idx <= 2 else (
                Standing.ZoneChoices.UEL if idx <= 4 else (
                    Standing.ZoneChoices.RELEGATION if total >= 6 and idx > total - 2 else Standing.ZoneChoices.MID
                )
            )
        )
    Standing.objects.bulk_update(rows, ["rank", "zone"])


@transaction.atomic
def rebuild_from_matches(season: Season) -> int:
    """Fallback calculation: rebuild standings from finished matches in the season."""
    from apps.matches.models import Match

    finished = Match.objects.filter(season=season, status=Match.StatusChoices.FINISHED).select_related(
        "home_team", "away_team"
    )
    table: dict[int, dict[str, Any]] = defaultdict(
        lambda: {"p": 0, "w": 0, "d": 0, "l": 0, "gf": 0, "ga": 0, "pts": 0, "form": []}
    )
    for m in finished:
        if m.home_score is None or m.away_score is None:
            continue
        h, a = table[m.home_team_id], table[m.away_team_id]
        h["p"] += 1
        a["p"] += 1
        h["gf"] += m.home_score
        h["ga"] += m.away_score
        a["gf"] += m.away_score
        a["ga"] += m.home_score
        if m.home_score > m.away_score:
            h["w"] += 1
            h["pts"] += 3
            h["form"].append("W")
            a["l"] += 1
            a["form"].append("L")
        elif m.home_score < m.away_score:
            a["w"] += 1
            a["pts"] += 3
            a["form"].append("W")
            h["l"] += 1
            h["form"].append("L")
        else:
            h["d"] += 1
            a["d"] += 1
            h["pts"] += 1
            a["pts"] += 1
            h["form"].append("D")
            a["form"].append("D")

    for team_id, stats in table.items():
        Standing.objects.update_or_create(
            season=season,
            team_id=team_id,
            defaults={
                "played": stats["p"],
                "won": stats["w"],
                "drawn": stats["d"],
                "lost": stats["l"],
                "goals_for": stats["gf"],
                "goals_against": stats["ga"],
                "goal_diff": stats["gf"] - stats["ga"],
                "points": stats["pts"],
                "form": "".join(stats["form"][-5:]),
            },
        )
    rerank_season(season)
    return len(table)
