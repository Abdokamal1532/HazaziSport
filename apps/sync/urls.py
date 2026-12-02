from django.urls import path

from apps.sync.views.center import (
    JobRunNowView,
    JobToggleView,
    LiveScoreNowView,
    ProviderTestView,
    ProviderToggleView,
    RunProgressPartialView,
    RunStopAllView,
    RunStopView,
    SofaScoreBootstrapView,
    SofaScoreHistory15YView,
    SyncCenterView,
    WipeSportsDataView,
)
from apps.sync.views.media_proxy import SofaScoreImageProxyView

app_name = "sync"

urlpatterns = [
    path("", SyncCenterView.as_view(), name="center"),
    path("bootstrap-sofascore/", SofaScoreBootstrapView.as_view(), name="bootstrap_sofascore"),
    path("history-15y-sofascore/", SofaScoreHistory15YView.as_view(), name="history_15y_sofascore"),
    path("livescore-now/", LiveScoreNowView.as_view(), name="livescore_now"),
    path("sofa-img/<str:kind>/<str:ext_id>/", SofaScoreImageProxyView.as_view(), name="sofa_img"),
    path("wipe-database/", WipeSportsDataView.as_view(), name="wipe_db"),
    path("runs/<int:pk>/progress-partial/", RunProgressPartialView.as_view(), name="run_progress_partial"),
    path("runs/<int:pk>/stop/", RunStopView.as_view(), name="run_stop"),
    path("runs/stop-all/", RunStopAllView.as_view(), name="run_stop_all"),
    path("providers/<str:provider>/test/", ProviderTestView.as_view(), name="provider_test"),
    path("providers/<str:provider>/toggle/", ProviderToggleView.as_view(), name="provider_toggle"),
    path("jobs/<int:pk>/toggle/", JobToggleView.as_view(), name="job_toggle"),
    path("jobs/<int:pk>/run/", JobRunNowView.as_view(), name="job_run"),
]
