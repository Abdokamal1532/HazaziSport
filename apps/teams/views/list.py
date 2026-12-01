from typing import Any

from django.views.generic import ListView

from apps.core.mixins import DashboardPermissionMixin, PerPageMixin
from apps.teams.forms import TeamMergeForm
from apps.teams.models import Team
from apps.teams.selectors.team_list import filter_teams, get_distinct_countries


class TeamListView(DashboardPermissionMixin, PerPageMixin, ListView):
    model = Team
    template_name = "teams/team_list.html"
    context_object_name = "teams"
    paginate_by = 20
    permission_required = "teams.view_team"

    def get_queryset(self):
        return filter_teams(self.request.GET)

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        ctx = super().get_context_data(**kwargs)
        ctx["countries"] = get_distinct_countries()
        ctx["view_mode"] = self.request.GET.get("view", "cards")
        ctx["merge_form"] = TeamMergeForm()
        return ctx
