from django.urls import path

from apps.core.views import DashboardHomeView

app_name = "core"

urlpatterns = [
    path("dashboard/", DashboardHomeView.as_view(), name="dashboard"),
]
