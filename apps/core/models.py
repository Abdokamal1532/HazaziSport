"""Abstract base model mixins shared across all Sports Content apps."""

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _


class TimeStampedModel(models.Model):
    """Adds indexed creation and modification timestamps (UTC)."""

    created_at = models.DateTimeField(_("Created at"), auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(_("Updated at"), auto_now=True, db_index=True)

    class Meta:
        abstract = True


class AuditedModel(TimeStampedModel):
    """Tracks which authenticated user created or last updated a record."""

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("Created by"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="%(app_label)s_%(class)s_created",
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("Updated by"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="%(app_label)s_%(class)s_updated",
    )

    class Meta:
        abstract = True


class ExternalIdsMixin(models.Model):
    """Dedicated nullable + unique external IDs per sports provider."""

    api_football_id = models.CharField(
        _("API-Football ID"), max_length=64, null=True, blank=True, unique=True, db_index=True
    )
    thesportsdb_id = models.CharField(
        _("TheSportsDB ID"), max_length=64, null=True, blank=True, unique=True, db_index=True
    )
    football_data_id = models.CharField(
        _("Football-Data ID"), max_length=64, null=True, blank=True, unique=True, db_index=True
    )
    espn_id = models.CharField(
        _("ESPN ID"), max_length=64, null=True, blank=True, unique=True, db_index=True
    )
    sportmonks_id = models.CharField(
        _("Sportmonks ID"), max_length=64, null=True, blank=True, unique=True, db_index=True
    )
    sofascore_id = models.CharField(
        _("SofaScore ID"), max_length=64, null=True, blank=True, unique=True, db_index=True
    )

    class Meta:
        abstract = True


class SyncTrackedMixin(models.Model):
    """Tracks data provenance and manual field locks protecting admin edits."""

    class SourceChoices(models.TextChoices):
        MANUAL = "manual", _("Manual")
        THESPORTSDB = "thesportsdb", "TheSportsDB"
        FOOTBALL_DATA = "football_data", "Football-Data"
        ESPN = "espn", "ESPN"
        SOFASCORE = "sofascore", "SofaScore"
        LIVESCORE = "livescore", "LiveScore"
        API_FOOTBALL = "api_football", "API-Football"
        SPORTMONKS = "sportmonks", "Sportmonks"

    source = models.CharField(
        _("Source"),
        max_length=32,
        choices=SourceChoices.choices,
        default=SourceChoices.MANUAL,
        db_index=True,
    )
    is_manual = models.BooleanField(_("Manually edited"), default=False, db_index=True)
    manual_locked_fields = models.JSONField(
        _("Manually locked fields"), default=list, blank=True
    )
    last_synced_at = models.DateTimeField(_("Last synced at"), null=True, blank=True)

    class Meta:
        abstract = True


class StoredMediaFile(TimeStampedModel):
    """Stores all uploaded media blobs (news, ads, players, media library) directly in Neon PostgreSQL."""

    name = models.CharField(_("File Path"), max_length=320, unique=True, db_index=True)
    content_type = models.CharField(_("Content Type"), max_length=120, default="application/octet-stream")
    data = models.BinaryField(_("Binary Data"))
    size = models.PositiveIntegerField(_("Size (bytes)"), default=0)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("Stored Media File")
        verbose_name_plural = _("Stored Media Files")

    def __str__(self) -> str:
        return self.name
