from django.views.generic import DetailView

from apps.core.mixins import DashboardPermissionMixin
from apps.players.models import Player


class PlayerDetailView(DashboardPermissionMixin, DetailView):
    model = Player
    template_name = "players/player_detail.html"
    context_object_name = "player"
    permission_required = "players.view_player"

    def get_queryset(self):
        return Player.objects.select_related("team")
