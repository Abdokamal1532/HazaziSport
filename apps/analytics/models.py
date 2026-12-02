"""First-party analytics models: IPIntelligence, VisitorSession, PageVisit & URLRedirect."""

from datetime import timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone


class IPIntelligence(models.Model):
    """30-day cached IP enrichment record (ASN, ISP, geo, VPN/hosting detection)."""

    class NetworkType(models.TextChoices):
        RESIDENTIAL = "residential", "سكني (ISP)"
        MOBILE = "mobile", "شبكة جوال"
        CORPORATE = "corporate", "شركة / مؤسسة"
        HOSTING = "hosting", "استضافة / VPN"
        UNKNOWN = "unknown", "غير معروف"

    ip_address = models.GenericIPAddressField(primary_key=True)
    country_name = models.CharField(max_length=150, blank=True)
    country_code = models.CharField(max_length=10, blank=True, db_index=True)
    region = models.CharField(max_length=120, blank=True)
    city = models.CharField(max_length=120, blank=True)
    timezone_name = models.CharField(max_length=100, blank=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    asn = models.CharField(max_length=64, blank=True)
    isp = models.CharField(max_length=255, blank=True)
    org_name = models.CharField(max_length=255, blank=True)
    network_type = models.CharField(max_length=20, choices=NetworkType.choices, default=NetworkType.UNKNOWN, db_index=True)
    is_vpn_or_hosting = models.BooleanField(default=False, db_index=True)
    updated_at = models.DateTimeField(auto_now=True, db_index=True)

    class Meta:
        verbose_name = "معلومات IP"
        verbose_name_plural = "معلومات IP"

    def __str__(self) -> str:
        return f"{self.ip_address} ({self.org_name or self.country_code})"


class VisitorSession(models.Model):
    """Single visitor session across Hazazi Sport public portal."""

    class DeviceType(models.TextChoices):
        DESKTOP = "desktop", "كمبيوتر"
        MOBILE = "mobile", "جوال"
        TABLET = "tablet", "تابلت"
        BOT = "bot", "بوت / زاحف"
        UNKNOWN = "unknown", "غير معروف"

    class FanTier(models.TextChoices):
        VIP = "vip", "مشجع VIP"
        ENGAGED = "engaged", "متفاعل"
        CASUAL = "casual", "عابر"
        BOUNCE = "bounce", "ارتداد"

    session_key = models.CharField(max_length=100, db_index=True)
    visitor_uuid = models.CharField(max_length=64, blank=True, db_index=True)
    ip_address = models.GenericIPAddressField(db_index=True)
    ip_intel = models.ForeignKey(IPIntelligence, on_delete=models.SET_NULL, null=True, blank=True, related_name="sessions")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="analytics_sessions")

    user_agent = models.TextField(blank=True)
    device_type = models.CharField(max_length=20, choices=DeviceType.choices, default=DeviceType.UNKNOWN, db_index=True)
    browser = models.CharField(max_length=80, blank=True)
    os = models.CharField(max_length=80, blank=True)
    screen_language = models.CharField(max_length=24, blank=True)

    country_code = models.CharField(max_length=10, blank=True, db_index=True)
    country_name = models.CharField(max_length=150, blank=True)
    region = models.CharField(max_length=100, blank=True)
    city = models.CharField(max_length=100, blank=True)

    referrer = models.TextField(blank=True)
    referrer_domain = models.CharField(max_length=200, blank=True)
    utm_source = models.CharField(max_length=160, blank=True)
    utm_medium = models.CharField(max_length=160, blank=True)
    utm_campaign = models.CharField(max_length=160, blank=True)

    landing_page = models.CharField(max_length=500, blank=True)
    exit_page = models.CharField(max_length=500, blank=True)
    page_views_count = models.PositiveIntegerField(default=1)
    is_new_visitor = models.BooleanField(default=True)

    fan_score = models.PositiveIntegerField(default=0, db_index=True)
    fan_tier = models.CharField(max_length=16, choices=FanTier.choices, default=FanTier.CASUAL, db_index=True)
    fan_reasons = models.JSONField(default=list, blank=True)

    first_seen = models.DateTimeField(default=timezone.now, db_index=True)
    last_seen = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ["-last_seen"]
        indexes = [
            models.Index(fields=["-last_seen"], name="hz_vses_last_idx"),
            models.Index(fields=["ip_address", "-last_seen"], name="hz_vses_ip_idx"),
            models.Index(fields=["country_code", "-last_seen"], name="hz_vses_cc_idx"),
            models.Index(fields=["device_type", "-last_seen"], name="hz_vses_dev_idx"),
        ]

    @property
    def duration_seconds(self) -> int:
        if self.last_seen and self.first_seen:
            return max(0, int((self.last_seen - self.first_seen).total_seconds()))
        return 0

    @property
    def duration_formatted(self) -> str:
        sec = self.duration_seconds
        if sec < 60:
            return f"{sec}ث"
        if sec < 3600:
            m, s = divmod(sec, 60)
            return f"{m}د {s}ث"
        h, rem = divmod(sec, 3600)
        return f"{h}س {rem // 60}د"

    @property
    def is_active(self) -> bool:
        return self.last_seen >= (timezone.now() - timedelta(minutes=15))

    def __str__(self) -> str:
        return f"{self.ip_address} [{self.country_code or '--'}] ({self.page_views_count}p)"


class PageVisit(models.Model):
    """Single page view within a VisitorSession tailored to Hazazi Sport entities."""

    class PageType(models.TextChoices):
        HOME = "home", "الرئيسية"
        MATCHES = "matches", "مركز المباريات"
        MATCH_DETAIL = "match_detail", "تفاصيل مباراة"
        COMPETITIONS = "competitions", "البطولات"
        LEAGUE_DETAIL = "league_detail", "صفحة بطولة"
        TEAM_DETAIL = "team_detail", "صفحة نادٍ"
        PLAYER_DETAIL = "player_detail", "صفحة لاعب"
        NEWS_LIST = "news_list", "الأخبار"
        ARTICLE_DETAIL = "article_detail", "مقال / خبر"
        SEARCH = "search", "البحث"
        FAVORITES = "favorites", "المفضلة"
        STATIC = "static", "صفحة ثابتة"
        OTHER = "other", "أخرى"

    session = models.ForeignKey(VisitorSession, on_delete=models.CASCADE, related_name="page_visits", db_index=True)
    ip_address = models.GenericIPAddressField(db_index=True)
    path = models.CharField(max_length=500, db_index=True)
    query_string = models.CharField(max_length=600, blank=True)
    page_type = models.CharField(max_length=24, choices=PageType.choices, default=PageType.OTHER, db_index=True)
    content_slug = models.CharField(max_length=320, blank=True, db_index=True)
    content_name = models.CharField(max_length=320, blank=True)
    status_code = models.IntegerField(default=200, db_index=True)
    referrer = models.TextField(blank=True)
    timestamp = models.DateTimeField(default=timezone.now, db_index=True)
    time_on_page_seconds = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        ordering = ["-timestamp"]
        indexes = [
            models.Index(fields=["-timestamp"], name="hz_pvis_ts_idx"),
            models.Index(fields=["page_type", "-timestamp"], name="hz_pvis_type_idx"),
            models.Index(fields=["status_code", "-timestamp"], name="hz_pvis_stat_idx"),
        ]

    def __str__(self) -> str:
        return f"[{self.page_type}] {self.path} ({self.status_code})"


class URLRedirect(models.Model):
    """SEO 301/302 redirect rules managed from the Analytics Command Center."""

    STATUS_CHOICES = ((301, "301 تحويل دائم (SEO)"), (302, "302 تحويل مؤقت"))

    old_path = models.CharField(max_length=500, unique=True, db_index=True)
    new_path = models.CharField(max_length=500)
    status_code = models.PositiveSmallIntegerField(choices=STATUS_CHOICES, default=301)
    is_active = models.BooleanField(default=True, db_index=True)
    hit_count = models.PositiveIntegerField(default=0)
    note = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-hit_count", "-created_at"]
        verbose_name = "تحويل رابط"
        verbose_name_plural = "تحويلات الروابط"

    def __str__(self) -> str:
        return f"{self.old_path} → {self.new_path} ({self.status_code})"


class PageSpeedSnapshot(models.Model):
    """Historical PageSpeed Insights audit record to track Mobile/Desktop performance over time."""

    url = models.URLField(max_length=500, db_index=True)
    mobile_perf = models.PositiveSmallIntegerField(default=0)
    mobile_seo = models.PositiveSmallIntegerField(default=0)
    desktop_perf = models.PositiveSmallIntegerField(default=0)
    desktop_seo = models.PositiveSmallIntegerField(default=0)
    mobile_lcp = models.CharField(max_length=32, blank=True)
    desktop_lcp = models.CharField(max_length=32, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "سجل PageSpeed"
        verbose_name_plural = "سجلات PageSpeed"

    def __str__(self) -> str:
        return f"{self.url} (M:{self.mobile_perf} / D:{self.desktop_perf})"


from apps.analytics.fan_models import FanActivity, FanFavorite, FanProfile, FanSearchLog  # noqa: E402, F401
