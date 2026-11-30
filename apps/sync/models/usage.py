"""ApiUsage, ProviderConfig (Kill Switch), and ProviderCoverage (Sportmonks plan coverage)."""

from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.models import TimeStampedModel


class ApiUsage(models.Model):
    provider = models.CharField(max_length=32, db_index=True)
    entity = models.CharField(max_length=40, default="default", db_index=True)
    window_key = models.CharField(max_length=32, db_index=True)
    count = models.PositiveIntegerField(default=0)

    class Meta:
        unique_together = [("provider", "entity", "window_key")]


class ProviderConfig(TimeStampedModel):
    """Per-provider Kill Switch, health status, and Sportmonks coverage summary."""

    provider = models.CharField(max_length=32, unique=True)
    display_name = models.CharField(max_length=80)
    is_enabled = models.BooleanField(_("Enabled"), default=True)
    last_health_ok = models.BooleanField(default=False)
    last_health_message = models.CharField(max_length=255, blank=True)
    last_checked_at = models.DateTimeField(null=True, blank=True)
    coverage_leagues = models.JSONField(_("Available Plan Leagues"), default=list, blank=True)

    class Meta:
        ordering = ["provider"]

    def __str__(self) -> str:
        return self.display_name


class ProviderCoverage(models.Model):
    """Explicit league coverage discovered via Sportmonks GET /leagues."""

    provider = models.CharField(max_length=32, db_index=True)
    external_league_id = models.CharField(max_length=64)
    league_name = models.CharField(max_length=160)
    country = models.CharField(max_length=80, blank=True)
    discovered_at = models.DateTimeField(default=timezone.now)

    class Meta:
        unique_together = [("provider", "external_league_id")]
        ordering = ["league_name"]
