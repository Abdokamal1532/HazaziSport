from django.views.generic import ListView

from apps.core.mixins import DashboardPermissionMixin
from apps.leagues.models import League
from apps.leagues.selectors.standings import get_leagues_overview


class LeagueListView(DashboardPermissionMixin, ListView):
    model = League
    template_name = "leagues/league_list.html"
    context_object_name = "leagues"
    permission_required = "leagues.view_league"

    def get_queryset(self):
        return get_leagues_overview()
