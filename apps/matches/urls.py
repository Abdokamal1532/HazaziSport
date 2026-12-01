from django.urls import path

from apps.matches.views.actions import (
    MatchBulkActionView,
    MatchCreateView,
    MatchDeleteView,
    MatchUnlockApiView,
    MatchUpdateView,
)
from apps.matches.views.detail import MatchDetailView, MatchLiveRefreshView, MatchSelectView
from apps.matches.views.list import LiveMatchesPartialView, MatchListView

app_name = "matches"

urlpatterns = [
    path("matches/", MatchListView.as_view(), name="list"),
    path("matches/live-partial/", LiveMatchesPartialView.as_view(), name="live_partial"),
    path("matches/create/", MatchCreateView.as_view(), name="create"),
    path("matches/bulk/", MatchBulkActionView.as_view(), name="bulk"),
    path("matches/<int:pk>/edit/", MatchUpdateView.as_view(), name="edit"),
    path("matches/<int:pk>/delete/", MatchDeleteView.as_view(), name="delete"),
    path("matches/<int:pk>/unlock/", MatchUnlockApiView.as_view(), name="unlock"),
    path("match-details/", MatchSelectView.as_view(), name="detail_select"),
    path("match-details/<int:pk>/", MatchDetailView.as_view(), name="detail"),
    path("match-details/<int:pk>/live-refresh/", MatchLiveRefreshView.as_view(), name="live_refresh"),
]
