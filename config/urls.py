"""Root URL configuration for Hazazi Sport."""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path

from apps.editorial.views.api import PublicAdsTxtView

urlpatterns = [
    path("ads.txt", PublicAdsTxtView.as_view(), name="ads_txt"),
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
    path("", include("apps.core.urls")),
    path("", include("apps.portal.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
