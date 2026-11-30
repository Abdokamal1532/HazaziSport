from typing import Any

from django.views.generic import ListView

from apps.core.mixins import DashboardPermissionMixin
from apps.players.models import Player
from apps.players.selectors.player_list import filter_players
from apps.teams.models import Team


class PlayerListView(DashboardPermissionMixin, ListView):
    model = Player
    template_name = "players/player_list.html"
    context_object_name = "players"
    paginate_by = 20
    permission_required = "players.view_player"

    def get_queryset(self):
        return filter_players(self.request.GET)

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        ctx = super().get_context_data(**kwargs)
        ctx["teams"] = Team.objects.order_by("name")
        ctx["positions"] = Player.PositionChoices.choices
        ctx["view_mode"] = self.request.GET.get("view", "cards")
        return ctx
