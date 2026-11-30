from django.urls import path

from apps.players.views.actions import (
    PlayerCreateView,
    PlayerDeleteView,
    PlayerEnrichFromApiView,
    PlayerUpdateView,
)
from apps.players.views.detail import PlayerDetailView
from apps.players.views.list import PlayerListView

app_name = "players"

urlpatterns = [
    path("", PlayerListView.as_view(), name="list"),
    path("create/", PlayerCreateView.as_view(), name="create"),
    path("<int:pk>/", PlayerDetailView.as_view(), name="detail"),
    path("<int:pk>/enrich/", PlayerEnrichFromApiView.as_view(), name="enrich"),
    path("<int:pk>/edit/", PlayerUpdateView.as_view(), name="edit"),
    path("<int:pk>/delete/", PlayerDeleteView.as_view(), name="delete"),
]
