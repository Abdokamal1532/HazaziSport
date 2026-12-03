"""Root URL configuration for Hazazi Sport."""

from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path

from apps.analytics.views.apis import track_page_time_beacon
from apps.core.storage import StoredMediaServeView
from apps.editorial.views.api import PublicAdsTxtView
from apps.editorial.views.news_sync import news_cron_api

urlpatterns = [
    path("ads.txt", PublicAdsTxtView.as_view(), name="ads_txt"),
    path("api/analytics/track-time/", track_page_time_beacon, name="analytics_track_time"),
    path("api/editorial/news-cron/", news_cron_api, name="editorial_news_cron"),
    path("media/<path:path>", StoredMediaServeView.as_view(), name="stored_media"),
    path("django-admin/", admin.site.urls),
    path("i18n/", include("django.conf.urls.i18n")),
    path(
        "accounts/login/",
        auth_views.LoginView.as_view(template_name="registration/login.html"),
        name="login",
    ),
    path("accounts/logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("dashboard/teams/", include("apps.teams.urls")),
    path("dashboard/leagues/", include("apps.leagues.urls")),
    path("dashboard/players/", include("apps.players.urls")),
    path("dashboard/", include("apps.matches.urls")),
    path("dashboard/sync/", include("apps.sync.urls")),
    path("dashboard/editorial/", include("apps.editorial.urls")),
    path("dashboard/analytics/", include("apps.analytics.urls")),
    path("", include("apps.core.urls")),
    path("", include("apps.portal.urls")),
]
