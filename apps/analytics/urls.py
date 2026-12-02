from django.urls import path

from apps.analytics.views import apis, fans, pages

app_name = "analytics"

urlpatterns = [
    path("", pages.AnalyticsOverviewView.as_view(), name="overview"),
    path("sports/", pages.AnalyticsSportsView.as_view(), name="sports"),
    path("visitors/", pages.AnalyticsVisitorsView.as_view(), name="visitors"),
    path("visitors/<int:pk>/", pages.AnalyticsJourneyView.as_view(), name="journey"),
    path("fans/", fans.AnalyticsFansListView.as_view(), name="fans"),
    path("fans/<int:pk>/", fans.AnalyticsFanDetailView.as_view(), name="fan_detail"),
    path("ga4/", pages.AnalyticsGA4View.as_view(), name="ga4"),
    path("gsc/", pages.AnalyticsGSCView.as_view(), name="gsc"),
    path("meta/", pages.AnalyticsMetaView.as_view(), name="meta"),
    path("health/", pages.AnalyticsHealthView.as_view(), name="health"),
    path("redirects/", pages.AnalyticsRedirectsView.as_view(), name="redirects"),
    path("redirects/<int:pk>/toggle/", pages.analytics_redirect_toggle, name="redirect_toggle"),
    path("redirects/<int:pk>/delete/", pages.analytics_redirect_delete, name="redirect_delete"),
    # JSON APIs & Exports
    path("api/overview/", apis.analytics_overview_api, name="api_overview"),
    path("api/pulse/", apis.analytics_pulse_api, name="api_pulse"),
    path("api/sports/", apis.analytics_sports_api, name="api_sports"),
    path("api/profile/<int:pk>/", apis.analytics_profile_api, name="api_profile"),
    path("api/ga4/", apis.analytics_ga4_api, name="api_ga4"),
    path("api/ga4/realtime/", apis.analytics_ga4_realtime_api, name="api_ga4_realtime"),
    path("api/gsc/", apis.analytics_gsc_api, name="api_gsc"),
    path("api/meta/", apis.analytics_meta_api, name="api_meta"),
    path("api/pagespeed/", apis.analytics_pagespeed_api, name="api_pagespeed"),
    path("api/clarity/", apis.analytics_clarity_api, name="api_clarity"),
    path("api/ai-insights/", apis.analytics_ai_insights_api, name="api_ai_insights"),
    path("api/ai-telegram/", apis.analytics_ai_telegram_api, name="api_ai_telegram"),
    path("api/export-csv/", apis.analytics_export_csv, name="export_csv"),
    path("api/weekly-cron/", apis.analytics_weekly_cron, name="weekly_cron"),
]
