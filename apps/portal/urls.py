from django.urls import path

from apps.portal.extra_views import (
    PortalFavoritesApiView,
    PortalFavoritesView,
    PortalRobotsTxtView,
    PortalSitemapXmlView,
    PortalStaticPageView,
)
from apps.portal.views import (
    PortalArticleDetailView,
    PortalCompetitionsView,
    PortalHomeView,
    PortalLeagueDetailView,
    PortalLiveScoresApiView,
    PortalMatchDetailView,
    PortalMatchesView,
    PortalNewsListView,
    PortalPlayerDetailView,
    PortalSearchView,
    PortalTeamDetailView,
)

app_name = "portal"

urlpatterns = [
    path("", PortalHomeView.as_view(), name="home"),
    path("matches/", PortalMatchesView.as_view(), name="matches"),
    path("match/<int:pk>/", PortalMatchDetailView.as_view(), name="match_detail"),
    path("competitions/", PortalCompetitionsView.as_view(), name="competitions"),
    path("competitions/<str:category>/", PortalCompetitionsView.as_view(), name="competitions_category"),
    path("league/<slug:slug>/", PortalLeagueDetailView.as_view(), name="league_detail"),
    path("team/<int:pk>/", PortalTeamDetailView.as_view(), name="team_detail"),
    path("player/<int:pk>/", PortalPlayerDetailView.as_view(), name="player_detail"),
    path("news/", PortalNewsListView.as_view(), name="news_list"),
    path("news/<str:slug>/", PortalArticleDetailView.as_view(), name="article_detail"),
    path("search/", PortalSearchView.as_view(), name="search"),
    path("favorites/", PortalFavoritesView.as_view(), name="favorites"),
    path("about/", PortalStaticPageView.as_view(page_key="about"), name="about"),
    path("privacy/", PortalStaticPageView.as_view(page_key="privacy"), name="privacy"),
    path("terms/", PortalStaticPageView.as_view(page_key="terms"), name="terms"),
    path("contact/", PortalStaticPageView.as_view(page_key="contact"), name="contact"),
    path("robots.txt", PortalRobotsTxtView.as_view(), name="robots_txt"),
    path("sitemap.xml", PortalSitemapXmlView.as_view(), name="sitemap_xml"),
    path("api/live-scores/", PortalLiveScoresApiView.as_view(), name="api_live_scores"),
    path("api/favorites-data/", PortalFavoritesApiView.as_view(), name="api_favorites"),
]
