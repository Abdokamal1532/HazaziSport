"""Team model with normalized name index, external IDs, and sync provenance."""

from django.db import models
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _

from apps.core.models import AuditedModel, ExternalIdsMixin, SyncTrackedMixin
from apps.core.utils.names import normalize_name
from apps.teams.models.venue import Venue


class Team(AuditedModel, ExternalIdsMixin, SyncTrackedMixin):
    name = models.CharField(_("Name"), max_length=160, db_index=True)
    name_ar = models.CharField(_("Arabic Name"), max_length=160, blank=True, db_index=True)
    short_name = models.CharField(_("Short Name"), max_length=12, blank=True)
    normalized_name = models.CharField(
        _("Normalized Name"), max_length=180, blank=True, db_index=True
    )
    slug = models.SlugField(_("Slug"), max_length=180, unique=True, blank=True)
    country = models.CharField(_("Country ISO"), max_length=8, blank=True, db_index=True)
    logo = models.ImageField(_("Logo"), upload_to="teams/", null=True, blank=True)
    logo_url = models.URLField(_("External Logo URL"), max_length=300, blank=True)
    banner_url = models.URLField(_("Banner URL"), max_length=300, blank=True)
    jersey_url = models.URLField(_("Jersey URL"), max_length=300, blank=True)
    website = models.URLField(_("Website"), max_length=300, blank=True)
    address = models.CharField(_("Address"), max_length=255, blank=True)
    club_colors = models.CharField(_("Club Colors Text"), max_length=120, blank=True)
    description = models.TextField(_("Description"), blank=True)
    fanart_urls = models.JSONField(_("Fanart URLs"), default=list, blank=True)
    social_links = models.JSONField(_("Social Links"), default=dict, blank=True)
    raw_api_data = models.JSONField(_("Full Raw API Data"), default=dict, blank=True)
    founded = models.PositiveSmallIntegerField(_("Founded"), null=True, blank=True)
    coach_name = models.CharField(_("Coach"), max_length=140, blank=True)
    coach_name_ar = models.CharField(_("Coach (AR)"), max_length=140, blank=True)
    coach_photo_url = models.URLField(_("Coach Photo URL"), max_length=300, blank=True)
    user_count = models.PositiveIntegerField(_("Followers Count"), null=True, blank=True)
    venue = models.ForeignKey(
        Venue,
        verbose_name=_("Venue"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="teams",
    )
    colors = models.JSONField(_("Official Colors"), default=list, blank=True)
    is_featured = models.BooleanField(_("Featured"), default=False, db_index=True)

    class Meta:
        ordering = ["-is_featured", "name"]
        verbose_name = _("Team")
        verbose_name_plural = _("Teams")

    def __str__(self) -> str:
        return self.name_ar or self.name

    @property
    def primary_color(self) -> str:
        return self.colors[0] if self.colors else "#1D4ED8"

    @property
    def crest_url(self) -> str:
        """Best available official club crest: uploaded -> logo_url -> provider CDN (0 API calls)."""
        if self.logo:
            return self.logo.url
        if self.logo_url:
            return self.logo_url
        if self.sofascore_id:
            return f"/dashboard/sync/sofa-img/team/{self.sofascore_id}/"
        if self.api_football_id:
            return f"https://media.api-sports.io/football/teams/{self.api_football_id}.png"
        if self.football_data_id:
            return f"https://crests.football-data.org/{self.football_data_id}.png"
        if self.espn_id:
            return f"https://a.espncdn.com/i/teamlogos/soccer/500/{self.espn_id}.png"
        return ""

    def save(self, *args, **kwargs) -> None:
        self.normalized_name = normalize_name(self.name)
        if not self.slug:
            base = slugify(self.name) or "team"
            self.slug = base
            idx = 1
            while Team.objects.filter(slug=self.slug).exclude(pk=self.pk).exists():
                idx += 1
                self.slug = f"{base}-{idx}"
        super().save(*args, **kwargs)
