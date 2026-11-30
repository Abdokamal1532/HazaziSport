from django.urls import path

from apps.teams.views.actions import (
    TeamCreateView,
    TeamDeleteView,
    TeamEnrichFromTheSportsDBView,
    TeamMergeView,
    TeamToggleFeaturedView,
    TeamUpdateView,
)
from apps.teams.views.detail import TeamDetailView
from apps.teams.views.list import TeamListView

app_name = "teams"

urlpatterns = [
    path("", TeamListView.as_view(), name="list"),
    path("create/", TeamCreateView.as_view(), name="create"),
    path("merge/", TeamMergeView.as_view(), name="merge"),
    path("<int:pk>/", TeamDetailView.as_view(), name="detail"),
    path("<int:pk>/enrich/", TeamEnrichFromTheSportsDBView.as_view(), name="enrich"),
    path("<int:pk>/edit/", TeamUpdateView.as_view(), name="edit"),
    path("<int:pk>/delete/", TeamDeleteView.as_view(), name="delete"),
    path("<int:pk>/toggle-featured/", TeamToggleFeaturedView.as_view(), name="toggle_featured"),
]
