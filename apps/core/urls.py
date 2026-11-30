from django.urls import path

from apps.core.views import DashboardHomeView, RootRedirectView

app_name = "core"

urlpatterns = [
    path("", RootRedirectView.as_view(), name="root"),
    path("dashboard/", DashboardHomeView.as_view(), name="dashboard"),
]
