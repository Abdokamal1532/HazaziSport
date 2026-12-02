"""Zero-Login Persistent Fan Profile models (Hybrid Cookie+LocalStorage Identity & Admin Soft-Delete Archive)."""

from __future__ import annotations

import secrets
import string

from django.db import models
from django.utils import timezone


def generate_sync_code() -> str:
    """Generate a human-friendly 8-char cross-device sync code like HZ-4K8M-92."""
    alphabet = string.ascii_uppercase + string.digits
    p1 = "".join(secrets.choice(alphabet) for _ in range(4))
    p2 = "".join(secrets.choice(string.digits) for _ in range(2))
    return f"HZ-{p1}-{p2}"


class FanProfile(models.Model):
    """Persistent anonymous fan profile across network/IP changes via signed cookie + localStorage mirror."""

    class Tier(models.TextChoices):
        NEW = "new", "مشجع جديد"
        ACTIVE = "active", "متابع نشط"
        PASSIONATE = "passionate", "عاشق الكرة"
        VIP = "vip", "مشجع VIP"

    fan_uuid = models.CharField(max_length=64, unique=True, db_index=True)
    sync_code = models.CharField(max_length=16, unique=True, default=generate_sync_code, db_index=True)
    nickname = models.CharField(max_length=60, blank=True)
    favorite_team_id = models.PositiveIntegerField(null=True, blank=True, db_index=True)

    country_code = models.CharField(max_length=10, blank=True, db_index=True)
    country_name = models.CharField(max_length=120, blank=True)
    region = models.CharField(max_length=120, blank=True, db_index=True)
    city = models.CharField(max_length=120, blank=True)
    timezone_name = models.CharField(max_length=80, blank=True)
    isp = models.CharField(max_length=200, blank=True)

    last_ip = models.GenericIPAddressField(null=True, blank=True, db_index=True)
    known_ips = models.JSONField(default=list, blank=True)
    device_type = models.CharField(max_length=20, blank=True)
    browser = models.CharField(max_length=60, blank=True)
    os = models.CharField(max_length=60, blank=True)
    known_devices = models.JSONField(default=list, blank=True)

    preferences = models.JSONField(default=dict, blank=True)
    total_visits = models.PositiveIntegerField(default=1)
    total_page_views = models.PositiveIntegerField(default=1)
    total_time_seconds = models.PositiveIntegerField(default=0)
    fan_tier = models.CharField(max_length=16, choices=Tier.choices, default=Tier.NEW, db_index=True)

    first_seen = models.DateTimeField(default=timezone.now, db_index=True)
    last_seen = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ["-last_seen"]
        verbose_name = "بروفايل مشجع"
        verbose_name_plural = "بروفايلات المشجعين"
        indexes = [
            models.Index(fields=["country_code", "-last_seen"], name="hz_fan_cc_idx"),
            models.Index(fields=["fan_tier", "-last_seen"], name="hz_fan_tier_idx"),
        ]

    @property
    def display_name(self) -> str:
        return self.nickname.strip() or f"مشجع هزازي #{self.pk or 0}"

    @property
    def location_label(self) -> str:
        parts = [p for p in (self.country_name, self.region or self.city) if p]
        return " · ".join(parts) if parts else "غير محدد (محلي)"

    def compute_tier(self) -> str:
        score = self.total_page_views + (self.total_visits * 3) + (self.total_time_seconds // 120)
        if score >= 80:
            return self.Tier.VIP
        if score >= 30:
            return self.Tier.PASSIONATE
        if score >= 10:
            return self.Tier.ACTIVE
        return self.Tier.NEW

    def __str__(self) -> str:
        return f"{self.display_name} ({self.country_code or 'LOCAL'})"


class FanFavorite(models.Model):
    """Server-synced favorite item (soft-removed on unfavorite so Admin keeps full history)."""

    class Kind(models.TextChoices):
        TEAM = "team", "فريق"
        LEAGUE = "league", "بطولة"
        MATCH = "match", "مباراة"
        PLAYER = "player", "لاعب"
        ARTICLE = "article", "خبر محفوظ"

    fan = models.ForeignKey(FanProfile, on_delete=models.CASCADE, related_name="favorites")
    kind = models.CharField(max_length=16, choices=Kind.choices, db_index=True)
    object_id = models.CharField(max_length=120, db_index=True)
    title = models.CharField(max_length=240, blank=True)
    url = models.CharField(max_length=400, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)
    removed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "مفضلة مشجع"
        verbose_name_plural = "مفضلات المشجعين"
        constraints = [
            models.UniqueConstraint(fields=["fan", "kind", "object_id"], name="hz_fan_fav_uniq"),
        ]

    def __str__(self) -> str:
        return f"{self.fan_id} · {self.kind}:{self.object_id}"


class FanActivity(models.Model):
    """Timestamped viewing history — fan can soft-delete (hidden_by_fan), Admin keeps permanently."""

    class Kind(models.TextChoices):
        MATCH = "match", "مباراة"
        ARTICLE = "article", "خبر"
        TEAM = "team", "فريق"
        PLAYER = "player", "لاعب"
        LEAGUE = "league", "بطولة"
        PAGE = "page", "صفحة"

    fan = models.ForeignKey(FanProfile, on_delete=models.CASCADE, related_name="activities")
    kind = models.CharField(max_length=16, choices=Kind.choices, default=Kind.PAGE, db_index=True)
    object_id = models.CharField(max_length=120, blank=True)
    title = models.CharField(max_length=260)
    url = models.CharField(max_length=500, db_index=True)
    duration_seconds = models.PositiveIntegerField(default=0)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    hidden_by_fan = models.BooleanField(default=False, db_index=True)
    hidden_at = models.DateTimeField(null=True, blank=True)
    visited_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ["-visited_at"]
        verbose_name = "نشاط مشجع"
        verbose_name_plural = "سجل أنشطة المشجعين"
        indexes = [
            models.Index(fields=["fan", "hidden_by_fan", "-visited_at"], name="hz_fan_act_vis_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.fan_id} · {self.title[:40]}"


class FanSearchLog(models.Model):
    """Search queries per fan — soft-deletable by fan, permanently visible to Admin for editorial insights."""

    fan = models.ForeignKey(FanProfile, on_delete=models.CASCADE, related_name="searches")
    query = models.CharField(max_length=200, db_index=True)
    results_count = models.PositiveIntegerField(default=0)
    hidden_by_fan = models.BooleanField(default=False, db_index=True)
    hidden_at = models.DateTimeField(null=True, blank=True)
    searched_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ["-searched_at"]
        verbose_name = "سجل بحث مشجع"
        verbose_name_plural = "سجلات بحث المشجعين"

    def __str__(self) -> str:
        return f"{self.fan_id} · {self.query}"
