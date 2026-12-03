"""Phase 0 views: Public portal shell verification view & 15s-cached live scores JSON API."""

from typing import Any

from django.core.cache import cache
from django.http import HttpRequest, JsonResponse
from django.views import View
from django.views.generic import TemplateView

from apps.matches.models import Match
from apps.portal.directory_service import get_competitions_page_data, get_league_detail_data
from apps.portal.entity_service import (
    get_player_detail_data,
    get_search_results,
    get_team_detail_data,
)
from apps.portal.match_service import get_match_detail_data
from apps.portal.news_service import get_article_detail_data, get_news_list_data
from apps.portal.personalized_news import get_personalized_for_you_news
from apps.portal.players_service import get_home_stars_data
from apps.portal.services import get_homepage_data, get_matches_page_data


class PortalHomeView(TemplateView):
    """Phase 1: Full public Homepage with Bento Hero News, Personalized For-You, Matches & Standings."""

    template_name = "portal/home.html"

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        ctx = super().get_context_data(**kwargs)
        ctx.update(get_homepage_data())
        ctx.update(get_home_stars_data())
        ctx.update(get_personalized_for_you_news(self.request, limit=4))
        return ctx


class PortalMatchesView(TemplateView):
    """Phase 2: Public Matches Center with Date Strip, Status, 7 Categories & Live 20s Sync."""

    template_name = "portal/matches.html"

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        ctx = super().get_context_data(**kwargs)
        ctx.update(
            get_matches_page_data(
                date_str=(self.request.GET.get("date") or "").strip(),
                status=(self.request.GET.get("status") or "all").strip(),
                category=(self.request.GET.get("category") or "").strip(),
                q=(self.request.GET.get("q") or "").strip(),
            )
        )
        return ctx


class PortalMatchDetailView(TemplateView):
    """Phase 3: Live Match Details (Lineups Pitch, Events Timeline, Stats, H2H, Standings, News)."""

    template_name = "portal/match_detail.html"

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        ctx = super().get_context_data(**kwargs)
        ctx.update(get_match_detail_data(self.kwargs["pk"]))
        return ctx


class PortalCompetitionsView(TemplateView):
    """Phase 4: 7 Competition Categories Directory (Leagues, Champions League, Cups, National, Women, Youth)."""

    template_name = "portal/competitions.html"

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        ctx = super().get_context_data(**kwargs)
        ctx.update(
            get_competitions_page_data(
                category=(self.kwargs.get("category") or self.request.GET.get("category") or "").strip(),
                q=(self.request.GET.get("q") or "").strip(),
            )
        )
        return ctx


class PortalLeagueDetailView(TemplateView):
    """Phase 5: League Detail Page (Seasons, Standings, Fixtures, Results, Teams & News)."""

    template_name = "portal/league_detail.html"

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        ctx = super().get_context_data(**kwargs)
        ctx.update(
            get_league_detail_data(
                slug=self.kwargs["slug"],
                season_id=(self.request.GET.get("season") or "").strip(),
            )
        )
        return ctx


class PortalNewsListView(TemplateView):
    """Phase 6: Public News Center with Category Pills, Search, Pagination & Most Read."""

    template_name = "portal/news_list.html"

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        ctx = super().get_context_data(**kwargs)
        try:
            page_num = max(1, int(self.request.GET.get("page") or 1))
        except ValueError:
            page_num = 1
        ctx.update(
            get_news_list_data(
                category=(self.request.GET.get("category") or "").strip(),
                q=(self.request.GET.get("q") or "").strip(),
                tag=(self.request.GET.get("tag") or "").strip(),
                page=page_num,
            )
        )
        return ctx


class PortalArticleDetailView(TemplateView):
    """Phase 7: Full Article Reader with Multi-Blocks, Gallery, In-Article Ads & SEO."""

    template_name = "portal/article_detail.html"

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        ctx = super().get_context_data(**kwargs)
        ctx.update(get_article_detail_data(self.kwargs["slug"]))
        return ctx


class PortalTeamDetailView(TemplateView):
    """Phase 8: Team Profile (Venue, Form, Fixtures, Results, Grouped Squad, Standings & News)."""

    template_name = "portal/team_detail.html"

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        ctx = super().get_context_data(**kwargs)
        ctx.update(get_team_detail_data(self.kwargs["pk"]))
        return ctx


class PortalPlayerDetailView(TemplateView):
    """Phase 9: Player Profile (Bio, Lineup Appearances, Live Ratings, Events & Related News)."""

    template_name = "portal/player_detail.html"

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        ctx = super().get_context_data(**kwargs)
        ctx.update(get_player_detail_data(self.kwargs["pk"]))
        return ctx


class PortalSearchView(TemplateView):
    """Phase 10: Unified 5-Section Search (Matches, Teams, Players, Leagues, News)."""

    template_name = "portal/search.html"

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        ctx = super().get_context_data(**kwargs)
        ctx.update(get_search_results(self.request.GET.get("q") or ""))
        return ctx


class PortalLiveScoresApiView(View):
    """15-second cached live scores JSON endpoint (500 users = 1 Neon query / 15s)."""

    def get(self, request: HttpRequest) -> JsonResponse:
        import time

        from apps.portal.live_trace import trace_box

        t0 = time.perf_counter()
        payload = cache.get("portal:live_scores_api_v1")
        src = "Django Memory Cache (15s TTL — 0 DB / 0 External API)"
        if payload is None:
            src = "Neon PostgreSQL DB (0 External API — reads synced matches)"
            qs = (
                Match.objects.filter(status__in=[Match.StatusChoices.LIVE, Match.StatusChoices.HALFTIME], is_hidden=False)
                .select_related("home_team", "away_team", "league")
                .only(
                    "id", "status", "minute", "clock_display",
                    "home_score", "away_score",
                    "home_team__id", "home_team__name", "home_team__name_ar",
                    "away_team__id", "away_team__name", "away_team__name_ar",
                    "league__id", "league__name", "league__name_ar",
                )
                .order_by("kickoff_at")[:60]
            )
            items = [
                {
                    "id": m.pk,
                    "home": m.home_team.name_ar or m.home_team.name,
                    "away": m.away_team.name_ar or m.away_team.name,
                    "league": m.league.name_ar or m.league.name,
                    "home_score": m.home_score,
                    "away_score": m.away_score,
                    "clock": m.clock_badge_text,
                    "pen": m.penalty_summary,
                }
                for m in qs
            ]
            payload = {"ok": True, "count": len(items), "matches": items}
            cache.set("portal:live_scores_api_v1", payload, 15)
        ms = int((time.perf_counter() - t0) * 1000)
        sample = ", ".join(f"{m['home']} {m['home_score']}-{m['away_score']} {m['away']} ({m['clock']})" for m in payload["matches"][:3])
        trace_box(
            "API /api/live-scores/",
            src,
            [f"Live matches returned: {payload['count']} | Elapsed={ms}ms", f"Sample: {sample or 'None'}"],
            color="cyan",
        )
        return JsonResponse(payload)
