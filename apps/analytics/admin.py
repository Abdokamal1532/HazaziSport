from django.contrib import admin

from apps.analytics.models import IPIntelligence, PageVisit, URLRedirect, VisitorSession


@admin.register(VisitorSession)
class VisitorSessionAdmin(admin.ModelAdmin):
    list_display = ("ip_address", "country_code", "device_type", "page_views_count", "fan_tier", "last_seen")
    list_filter = ("device_type", "fan_tier", "country_code")
    search_fields = ("ip_address", "city", "landing_page")


@admin.register(PageVisit)
class PageVisitAdmin(admin.ModelAdmin):
    list_display = ("page_type", "path", "status_code", "time_on_page_seconds", "timestamp")
    list_filter = ("page_type", "status_code")
    search_fields = ("path", "content_slug")


@admin.register(URLRedirect)
class URLRedirectAdmin(admin.ModelAdmin):
    list_display = ("old_path", "new_path", "status_code", "is_active", "hit_count")
    list_filter = ("status_code", "is_active")
    search_fields = ("old_path", "new_path")


admin.site.register(IPIntelligence)
