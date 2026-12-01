from django.urls import path

from apps.leagues.views.list import CupsListView, LeagueListView, LeagueUpdateView
from apps.leagues.views.standings import (
    LeagueStandingsView,
    LeagueToggleActiveView,
    StandingManualEditView,
)

app_name = "leagues"

urlpatterns = [
    path("", LeagueListView.as_view(), name="list"),
    path("cups/", CupsListView.as_view(), name="cups"),
    path("<int:pk>/edit/", LeagueUpdateView.as_view(), name="edit"),
    path("<int:pk>/standings/", LeagueStandingsView.as_view(), name="standings"),
    path("<int:pk>/toggle/", LeagueToggleActiveView.as_view(), name="toggle"),
    path("standing/<int:pk>/manual-edit/", StandingManualEditView.as_view(), name="standing_edit"),
]
