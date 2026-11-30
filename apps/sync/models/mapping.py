"""PendingMapping, LeagueProviderMap, and SeasonProviderMap models."""

from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.core.models import TimeStampedModel
from apps.leagues.models import League, Season


class PendingMapping(TimeStampedModel):
    class StatusChoices(models.TextChoices):
        PENDING = "pending", _("معلّق")
        RESOLVED = "resolved", _("تم الربط")
        IGNORED = "ignored", _("متجاهَل")

    entity_type = models.CharField(max_length=24, db_index=True)  # team | player | match
    provider = models.CharField(max_length=32, db_index=True)
    external_id = models.CharField(max_length=80, db_index=True)
    payload = models.JSONField(default=dict)
    candidates = models.JSONField(default=list)
    best_score = models.FloatField(default=0.0)
    status = models.CharField(max_length=16, choices=StatusChoices.choices, default=StatusChoices.PENDING, db_index=True)
    resolved_to = models.PositiveBigIntegerField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        unique_together = [("entity_type", "provider", "external_id")]


class LeagueProviderMap(models.Model):
    """Explicit deterministic mapping between internal League and provider ID/code."""

    league = models.ForeignKey(League, on_delete=models.CASCADE, related_name="provider_maps")
    provider = models.CharField(max_length=32, db_index=True)
    external_id = models.CharField(max_length=64)

    class Meta:
        unique_together = [("provider", "external_id")]


class SeasonProviderMap(models.Model):
    """Explicit deterministic mapping between internal Season and provider season ID/label."""

    season = models.ForeignKey(Season, on_delete=models.CASCADE, related_name="provider_maps")
    provider = models.CharField(max_length=32, db_index=True)
    external_id = models.CharField(max_length=64)

    class Meta:
        unique_together = [("provider", "external_id")]
