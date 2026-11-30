from typing import Any

from django.views.generic import DetailView

from apps.core.mixins import DashboardPermissionMixin
from apps.teams.models import Team


class TeamDetailView(DashboardPermissionMixin, DetailView):
    model = Team
    template_name = "teams/team_detail.html"
    context_object_name = "team"
    permission_required = "teams.view_team"

    def get_queryset(self):
        return Team.objects.select_related("venue")

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        ctx = super().get_context_data(**kwargs)
        team = self.object
        ctx["players"] = team.players.all() if hasattr(team, "players") else []
        ctx["standings"] = team.standings.select_related("season__league").all()[:5] if hasattr(team, "standings") else []
        return ctx
