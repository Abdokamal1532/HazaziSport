from django.urls import path

from apps.sync.views.center import (
    EnrichIncompletePlayersView,
    JobRunNowView,
    JobToggleView,
    PendingBulkResolveView,
    PendingResolveView,
    ProviderTestView,
    ProviderToggleView,
    RunProgressPartialView,
    SyncAllNowView,
    SyncCenterView,
    WipeSportsDataView,
)

app_name = "sync"

urlpatterns = [
    path("", SyncCenterView.as_view(), name="center"),
    path("sync-all/", SyncAllNowView.as_view(), name="sync_all"),
    path("enrich-players-tsdb/", EnrichIncompletePlayersView.as_view(), name="enrich_players_tsdb"),
    path("wipe-database/", WipeSportsDataView.as_view(), name="wipe_db"),
    path("runs/<int:pk>/progress-partial/", RunProgressPartialView.as_view(), name="run_progress_partial"),
    path("providers/<str:provider>/test/", ProviderTestView.as_view(), name="provider_test"),
    path("providers/<str:provider>/toggle/", ProviderToggleView.as_view(), name="provider_toggle"),
    path("jobs/<int:pk>/toggle/", JobToggleView.as_view(), name="job_toggle"),
    path("jobs/<int:pk>/run/", JobRunNowView.as_view(), name="job_run"),
    path("pending/bulk-resolve/", PendingBulkResolveView.as_view(), name="pending_bulk_resolve"),
    path("pending/<int:pk>/resolve/", PendingResolveView.as_view(), name="pending_resolve"),
]
