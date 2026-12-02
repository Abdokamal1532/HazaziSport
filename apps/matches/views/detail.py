from datetime import datetime
from typing import Any

from django.contrib import messages
from django.core.cache import cache
from django.db.models import Q
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import redirect
from django.views import View
from django.views.generic import DetailView, ListView

from apps.core.mixins import DashboardPermissionMixin, PerPageMixin
from apps.leagues.models import Standing
from apps.matches.models import Match, MatchEvent
from apps.matches.selectors.match_detail import (
    get_events,
    get_lineup_changes,
    get_lineups,
    get_match_header,
)
from apps.matches.selectors.match_list import filter_matches
from apps.portal.match_service import _build_pitch_lines
from apps.sync.services.live_pulse import refresh_single_match_live


def _parse_stat_num(raw: Any) -> float:
    cleaned = str(raw or "0").replace("%", "").strip()
    try:
        return max(0.0, float(cleaned))
    except ValueError:
        return 0.0


def _build_overview_stats(stats: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for st in (stats or [])[:8]:
        h_val, a_val = _parse_stat_num(st.get("home")), _parse_stat_num(st.get("away"))
        total = h_val + a_val
        h_pct = int(round((h_val / total) * 100)) if total > 0 else 50
        rows.append({
            "label": st.get("label", ""),
            "home": st.get("home", "0"),
            "away": st.get("away", "0"),
            "home_pct": max(8, min(92, h_pct)),
            "away_pct": max(8, min(92, 100 - h_pct)),
        })
    return rows


def _build_momentum_bars(graph: dict[str, Any]) -> list[dict[str, Any]]:
    pts = (graph or {}).get("graphPoints") or []
    if not pts:
        return []
    sampled = pts[-36:]
    max_abs = max((abs(float(p.get("value") or 0)) for p in sampled), default=1.0) or 1.0
    return [
        {
            "minute": int(p.get("minute") or 0),
            "side": "home" if float(p.get("value") or 0) >= 0 else "away",
            "height": max(14, int(abs(float(p.get("value") or 0)) / max_abs * 100)),
        }
        for p in sampled
    ]


def _build_h2h_context(match: Match, scope: str = "all") -> dict[str, Any]:
    """Ultra-fast H2H using .values() (0 Team JOINs, only scalar fields) + 60s cache."""
    h_id, a_id = match.home_team_id, match.away_team_id
    cache_key = f"h2h_v2:{match.pk}:{min(h_id, a_id)}:{max(h_id, a_id)}:{scope}"
    if cached := cache.get(cache_key):
        return cached

    home_label, away_label = str(match.home_team), str(match.away_team)
    team_names = {h_id: home_label, a_id: away_label}

    qs = (
        Match.objects.filter(Q(home_team_id=h_id, away_team_id=a_id) | Q(home_team_id=a_id, away_team_id=h_id))
        .exclude(pk=match.pk)
        .order_by("-kickoff_at")
    )
    if scope == "league":
        qs = qs.filter(league_id=match.league_id)

    limit = 5 if scope == "last5" else 25
    rows = list(
        qs.values(
            "id", "home_team_id", "away_team_id", "kickoff_at", "status",
            "home_score", "away_score", "league__name_ar", "league__name",
        )[:limit]
    )

    h_wins, draws, a_wins, h_goals, a_goals, finished_n = 0, 0, 0, 0, 0, 0
    items: list[dict[str, Any]] = []
    for r in rows:
        hs, as_ = r["home_score"], r["away_score"]
        if hs is not None and as_ is not None and r["status"] == Match.StatusChoices.FINISHED:
            finished_n += 1
            score_for_h = hs if r["home_team_id"] == h_id else as_
            score_for_a = as_ if r["home_team_id"] == h_id else hs
            h_goals += score_for_h
            a_goals += score_for_a
            if score_for_h > score_for_a:
                h_wins += 1
                winner_side, winner_label = "home", f"فوز {home_label}"
            elif score_for_a > score_for_h:
                a_wins += 1
                winner_side, winner_label = "away", f"فوز {away_label}"
            else:
                draws += 1
                winner_side, winner_label = "draw", "تعادل"
        else:
            winner_side, winner_label = "upcoming", "قادمة"
        items.append({
            "id": r["id"],
            "kickoff_at": r["kickoff_at"],
            "league_name": r["league__name_ar"] or r["league__name"] or "",
            "home_name": team_names.get(r["home_team_id"], home_label),
            "away_name": team_names.get(r["away_team_id"], away_label),
            "home_score": hs,
            "away_score": as_,
            "winner_side": winner_side,
            "winner_label": winner_label,
        })

    base = max(1, finished_n)
    data = {
        "h2h_scope": scope,
        "h2h_items": items,
        "h2h_total": len(items),
        "h2h_finished": finished_n,
        "h2h_home_wins": h_wins,
        "h2h_draws": draws,
        "h2h_away_wins": a_wins,
        "h2h_home_goals": h_goals,
        "h2h_away_goals": a_goals,
        "h2h_home_pct": int(round(h_wins / base * 100)) if finished_n else 33,
        "h2h_draw_pct": int(round(draws / base * 100)) if finished_n else 34,
        "h2h_away_pct": int(round(a_wins / base * 100)) if finished_n else 33,
    }
    cache.set(cache_key, data, 60)
    return data


class MatchSelectView(DashboardPermissionMixin, PerPageMixin, ListView):
    """Match picker screen at /dashboard/match-details/ showing live & upcoming matches."""

    model = Match
    template_name = "matches/match_select.html"
    context_object_name = "matches"
    paginate_by = 20
    permission_required = "matches.view_match"

    def get_queryset(self):
        return filter_matches(self.request.GET)


class MatchDetailView(DashboardPermissionMixin, DetailView):
    model = Match
    template_name = "matches/match_detail.html"
    context_object_name = "match"
    permission_required = "matches.view_match"

    def get_object(self, queryset=None) -> Match:
        return get_match_header(self.kwargs["pk"])

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        ctx = super().get_context_data(**kwargs)
        match = self.object
        tab = self.request.GET.get("tab", "overview")
        ctx["tab"] = tab

        events = list(get_events(match))
        goal_types = {MatchEvent.EventType.GOAL, MatchEvent.EventType.PENALTY, MatchEvent.EventType.OWN_GOAL}
        ctx["home_goals"] = [e for e in events if e.type in goal_types and e.team_id == match.home_team_id]
        ctx["away_goals"] = [e for e in events if e.type in goal_types and e.team_id == match.away_team_id]
        ctx["events_count"] = len(events)

        if tab == "overview":
            ctx["events"] = events
            ctx["lineups"] = get_lineups(match)
            ctx["overview_stats"] = _build_overview_stats(match.stats)
            ctx["momentum_bars"] = _build_momentum_bars(match.momentum_graph)
            minute_val = 90 if match.status == Match.StatusChoices.FINISHED else (match.minute or 0)
            ctx["minute_pct"] = max(0, min(100, int(minute_val / 90 * 100)))
            st_qs = Standing.objects.filter(
                season__league=match.league, team_id__in=[match.home_team_id, match.away_team_id]
            ).order_by("-season__is_current", "-updated_at")
            st_map: dict[int, Standing] = {}
            for row in st_qs:
                st_map.setdefault(row.team_id, row)
            ctx["home_standing"] = st_map.get(match.home_team_id)
            ctx["away_standing"] = st_map.get(match.away_team_id)
        elif tab == "lineups":
            lineups = get_lineups(match)
            side = self.request.GET.get("side", "home")
            active_lu = lineups.get("away") if (side == "away" and lineups.get("away")) else lineups.get("home")
            starters = [lp for lp in active_lu.players.all() if lp.role == "starter"] if active_lu else []
            ctx["lineups"] = lineups
            ctx["lineup_side"] = side
            ctx["active_lineup"] = active_lu
            ctx["active_team_color"] = (match.away_team if side == "away" else match.home_team).primary_color
            ctx["pitch_rows"] = list(reversed(_build_pitch_lines(starters, active_lu.formation if active_lu else "")))
        elif tab == "changes":
            ctx["changes"] = get_lineup_changes(match)
        elif tab == "events":
            ctx["events"] = events
        elif tab == "stats":
            ctx["overview_stats"] = _build_overview_stats(match.stats)
        elif tab == "h2h":
            ctx.update(_build_h2h_context(match, self.request.GET.get("h2h_scope", "all")))
        return ctx


class MatchLiveRefreshView(DashboardPermissionMixin, View):
    """Refresh live score, ALL goals/cards/subs, lineups & stats for one match on demand or every 20s."""

    permission_required = "matches.view_match"

    def get(self, request: HttpRequest, pk: int) -> HttpResponse:
        match = get_match_header(pk)
        ts = datetime.now().strftime("%H:%M:%S")
        print(f"[{ts}] 🔄 [PAGE LIVE-REFRESH 20s] تحديث مباشر للمباراة #{pk} ({match})...", flush=True)
        res = refresh_single_match_live(match)
        print(
            f"[{ts}] ✔ [PAGE LIVE-REFRESH 20s] #{pk} النتيجة: {match.home_score}-{match.away_score} "
            f"({match.minute}') | +{res['events']} أحداث | إحصائيات: {res['stats']}",
            flush=True,
        )
        return JsonResponse({"ok": True, **res})

    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        match = get_match_header(pk)
        res = refresh_single_match_live(match)
        if any(res.values()):
            messages.success(
                request,
                f"تم تحديث المباراة حيّاً ✔ (التشكيلة: {res['lineups']} · الأحداث/الأهداف: {res['events']} · الإحصائيات: {res['stats']})",
            )
        else:
            messages.info(request, "لا تتوفر تحديثات جديدة من المزوّد لهذه المباراة حالياً.")
        return redirect(request.META.get("HTTP_REFERER") or f"/dashboard/match-details/{pk}/")
