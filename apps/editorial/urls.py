from django.urls import path

from apps.editorial.views import (
    AdCreateView,
    AdDeleteView,
    AdGlobalSettingsView,
    AdPreviewView,
    AdsListView,
    AdToggleView,
    AdUpdateView,
    EditorialAdClickApiView,
    EditorialAdsApiView,
    EditorialInlineUploadApiView,
    EditorialLookupApiView,
    EditorialNewsApiView,
    MediaDeleteView,
    MediaLibraryView,
    MediaUploadView,
    NewsBulkActionView,
    NewsCreateView,
    NewsDeleteView,
    NewsExportCsvView,
    NewsListView,
    NewsUpdateView,
)
from apps.editorial.views.news_sync import NewsFetchNowView

app_name = "editorial"

urlpatterns = [
    # News & Rich Editor
    path("news/", NewsListView.as_view(), name="news_list"),
    path("news/fetch-now/", NewsFetchNowView.as_view(), name="news_fetch_now"),
    path("news/create/", NewsCreateView.as_view(), name="news_create"),
    path("news/<int:pk>/edit/", NewsUpdateView.as_view(), name="news_edit"),
    path("news/<int:pk>/delete/", NewsDeleteView.as_view(), name="news_delete"),
    path("news/bulk/", NewsBulkActionView.as_view(), name="news_bulk"),
    path("news/export-csv/", NewsExportCsvView.as_view(), name="news_export_csv"),
    # Ads Manager
    path("ads/", AdsListView.as_view(), name="ads_list"),
    path("ads/create/", AdCreateView.as_view(), name="ad_create"),
    path("ads/<int:pk>/edit/", AdUpdateView.as_view(), name="ad_edit"),
    path("ads/<int:pk>/preview/", AdPreviewView.as_view(), name="ad_preview"),
    path("ads/<int:pk>/toggle/", AdToggleView.as_view(), name="ad_toggle"),
    path("ads/<int:pk>/delete/", AdDeleteView.as_view(), name="ad_delete"),
    path("ads/settings/", AdGlobalSettingsView.as_view(), name="ads_settings"),
    # Media Library
    path("media/", MediaLibraryView.as_view(), name="media_list"),
    path("media/upload/", MediaUploadView.as_view(), name="media_upload"),
    path("media/<int:pk>/delete/", MediaDeleteView.as_view(), name="media_delete"),
    # Connect-Ready JSON APIs & Async Lookups
    path("api/lookup/<str:kind>/", EditorialLookupApiView.as_view(), name="api_lookup"),
    path("api/upload-inline/", EditorialInlineUploadApiView.as_view(), name="api_upload_inline"),
    path("api/news/", EditorialNewsApiView.as_view(), name="api_news"),
    path("api/ads/", EditorialAdsApiView.as_view(), name="api_ads"),
    path("api/ads/<int:pk>/click/", EditorialAdClickApiView.as_view(), name="api_ad_click"),
]
