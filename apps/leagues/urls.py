from django.urls import path

from apps.leagues.views.list import LeagueListView
from apps.leagues.views.standings import (
    LeagueStandingsView,
    LeagueToggleActiveView,
    StandingManualEditView,
)

app_name = "leagues"

urlpatterns = [
    path("", LeagueListView.as_view(), name="list"),
    path("<int:pk>/standings/", LeagueStandingsView.as_view(), name="standings"),
    path("<int:pk>/toggle/", LeagueToggleActiveView.as_view(), name="toggle"),
    path("standing/<int:pk>/manual-edit/", StandingManualEditView.as_view(), name="standing_edit"),
]
