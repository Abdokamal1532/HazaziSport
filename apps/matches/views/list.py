from typing import Any

from django.core.cache import cache
from django.views.generic import ListView, TemplateView

from apps.core.mixins import DashboardPermissionMixin, PerPageMixin
from apps.leagues.models import League
from apps.matches.forms import MatchForm
from apps.matches.models import Match
from apps.matches.selectors.match_list import count_live_matches, filter_matches, get_live_matches
from apps.teams.models import Team


class MatchListView(DashboardPermissionMixin, PerPageMixin, ListView):
    model = Match
    template_name = "matches/match_list.html"
    context_object_name = "matches"
    paginate_by = 20
    permission_required = "matches.view_match"

    def get_queryset(self):
        return filter_matches(self.request.GET)

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        ctx = super().get_context_data(**kwargs)
        ctx["leagues"] = cache.get_or_set(
            "dropdown_leagues_v1",
            lambda: list(League.objects.only("id", "name", "name_ar").order_by("name")),
            60,
        )
        ctx["teams"] = cache.get_or_set(
            "dropdown_teams_v1",
            lambda: list(Team.objects.only("id", "name", "name_ar").order_by("name")),
            60,
        )
        ctx["statuses"] = Match.StatusChoices.choices
        ctx["sources"] = Match.SourceChoices.choices
        ctx["categories"] = League.CategoryChoices.choices
        ctx["view_mode"] = self.request.GET.get("view", "table")
        ctx["create_form"] = MatchForm()
        ctx["live_matches"] = get_live_matches()
        return ctx


class LiveMatchesPartialView(DashboardPermissionMixin, TemplateView):
    """Reads live matches strictly from DB/Cache (0 external API calls on visitor requests)."""

    template_name = "matches/partials/live_strip.html"
    permission_required = "matches.view_match"

    def get(self, request, *args: Any, **kwargs: Any):
        from datetime import datetime

        response = super().get(request, *args, **kwargs)
        cnt = count_live_matches()
        response["X-Live-Count"] = str(cnt)
        print(f"[{datetime.now().strftime('%H:%M:%S')}] 🔄 [PAGE LIVE-REFRESH 20s] تحديث شريط المباريات المباشرة ({cnt} مباشر)", flush=True)
        return response

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        ctx = super().get_context_data(**kwargs)
        ctx["live_matches"] = get_live_matches()
        ctx["live_count"] = count_live_matches()
        return ctx
