"""Read-only selectors for leagues, seasons, and standings (strict .only() for minimal Neon payload)."""

from collections import defaultdict
from typing import Any

from django.db.models import Prefetch, QuerySet

from apps.leagues.models import League, Season, Standing
from apps.matches.models import Match


def get_leagues_overview() -> QuerySet[League]:
    """Return ONLY visible league text fields + current season label (zero JSON/blobs)."""
    current_seasons = Prefetch(
        "seasons",
        queryset=Season.objects.filter(is_current=True).only("id", "league_id", "label", "is_current"),
        to_attr="current_seasons",
    )
    return League.objects.only(
        "id", "name", "name_ar", "country", "country_name", "category", "is_active", "is_featured", "logo_url"
    ).prefetch_related(current_seasons)


def get_current_season(league: League) -> Season | None:
    return (
        league.seasons.only("id", "league_id", "label", "is_current").filter(is_current=True).first()
        or league.seasons.only("id", "league_id", "label", "is_current").first()
    )


def get_season_standings(season: Season | None) -> QuerySet[Standing]:
    if not season:
        return Standing.objects.none()
    return (
        Standing.objects.filter(season=season)
        .select_related("team")
        .only(
            "id", "season_id", "rank", "played", "won", "drawn", "lost",
            "goals_for", "goals_against", "goal_diff", "points",
            "form", "zone", "is_manual", "manual_edit_reason",
            "team__id", "team__name", "team__name_ar", "team__short_name", "team__colors", "team__logo_url",
        )
        .order_by("rank", "-points", "-goal_diff")
    )


_FORM_META: dict[str, tuple[str, str]] = {
    "W": ("فوز", "win"),
    "D": ("تعادل", "draw"),
    "L": ("خسارة", "loss"),
}


def enrich_standings_with_form(league: League, rows: list[Standing]) -> dict[str, Any]:
    """Attach last-5 form badges (from Standing.form or computed from finished matches) & KPI summary."""
    if not rows:
        return {"teams_count": 0, "total_goals": 0, "total_matches": 0, "leader": None}

    missing_ids = [r.team_id for r in rows if not (r.form or "").strip()]
    computed: dict[int, list[str]] = defaultdict(list)

    if missing_ids:
        recent = (
            Match.objects.filter(league_id=league.pk, status=Match.StatusChoices.FINISHED)
            .exclude(home_score__isnull=True)
            .exclude(away_score__isnull=True)
            .order_by("-kickoff_at")
            .values_list("home_team_id", "away_team_id", "home_score", "away_score")[:400]
        )
        missing_set = set(missing_ids)
        for h_id, a_id, hs, aws in recent:
            if h_id in missing_set and len(computed[h_id]) < 5:
                computed[h_id].append("W" if hs > aws else ("D" if hs == aws else "L"))
            if a_id in missing_set and len(computed[a_id]) < 5:
                computed[a_id].append("W" if aws > hs else ("D" if hs == aws else "L"))

    for r in rows:
        raw_chars = [c for c in (r.form or "").upper() if c in _FORM_META][:5]
        if not raw_chars:
            # Reverse so oldest -> newest reads naturally
            raw_chars = list(reversed(computed.get(r.team_id, [])[:5]))
        r.form_items = [
            {"code": c, "label": _FORM_META[c][0], "css": _FORM_META[c][1]}
            for c in raw_chars
        ]

    total_goals = sum(r.goals_for or 0 for r in rows)
    total_matches = sum(r.played or 0 for r in rows) // 2
    return {
        "teams_count": len(rows),
        "total_goals": total_goals,
        "total_matches": total_matches,
        "leader": rows[0],
    }
