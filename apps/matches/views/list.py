from typing import Any

from django.views.generic import ListView, TemplateView

from apps.core.mixins import DashboardPermissionMixin
from apps.leagues.models import League
from apps.matches.forms import MatchForm
from apps.matches.models import Match
from apps.matches.selectors.match_list import count_live_matches, filter_matches, get_live_matches
from apps.sync.services.live_pulse import trigger_live_pulse_async
from apps.teams.models import Team


class MatchListView(DashboardPermissionMixin, ListView):
    model = Match
    template_name = "matches/match_list.html"
    context_object_name = "matches"
    paginate_by = 20
    permission_required = "matches.view_match"

    def get_queryset(self):
        return filter_matches(self.request.GET)

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        trigger_live_pulse_async()
        ctx = super().get_context_data(**kwargs)
        ctx["leagues"] = League.objects.order_by("name")
        ctx["teams"] = Team.objects.order_by("name")
        ctx["statuses"] = Match.StatusChoices.choices
        ctx["sources"] = Match.SourceChoices.choices
        ctx["view_mode"] = self.request.GET.get("view", "table")
        ctx["create_form"] = MatchForm()
        ctx["live_matches"] = get_live_matches()
        return ctx


class LiveMatchesPartialView(DashboardPermissionMixin, TemplateView):
    """Lightweight HTML partial refreshed every 60s by live_refresh.js with live API pulse."""

    template_name = "matches/partials/live_strip.html"
    permission_required = "matches.view_match"

    def get(self, request, *args: Any, **kwargs: Any):
        trigger_live_pulse_async()
        response = super().get(request, *args, **kwargs)
        response["X-Live-Count"] = str(count_live_matches())
        return response

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        ctx = super().get_context_data(**kwargs)
        ctx["live_matches"] = get_live_matches()
        ctx["live_count"] = count_live_matches()
        return ctx
