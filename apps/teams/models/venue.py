"""Venue (stadium) model."""

from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.core.models import AuditedModel


class Venue(AuditedModel):
    name = models.CharField(_("Name"), max_length=160, db_index=True)
    city = models.CharField(_("City"), max_length=120, blank=True)
    country = models.CharField(_("Country ISO"), max_length=8, blank=True, db_index=True)
    capacity = models.PositiveIntegerField(_("Capacity"), null=True, blank=True)
    image = models.ImageField(_("Image"), upload_to="venues/", null=True, blank=True)
    thesportsdb_id = models.CharField(_("TheSportsDB ID"), max_length=40, blank=True, db_index=True)
    sofascore_id = models.CharField(_("SofaScore ID"), max_length=40, blank=True, db_index=True)
    latitude = models.FloatField(_("Latitude"), null=True, blank=True)
    longitude = models.FloatField(_("Longitude"), null=True, blank=True)
    thumb_url = models.URLField(_("Thumb URL"), max_length=300, blank=True)
    logo_url = models.URLField(_("Logo URL"), max_length=300, blank=True)
    map_url = models.URLField(_("Map URL"), max_length=300, blank=True)
    website = models.URLField(_("Website"), max_length=300, blank=True)
    description = models.TextField(_("Description"), blank=True)
    timezone_name = models.CharField(_("Timezone"), max_length=60, blank=True)
    formed_year = models.PositiveSmallIntegerField(_("Opened Year"), null=True, blank=True)
    fanart_urls = models.JSONField(_("Fanart URLs"), default=list, blank=True)
    raw_api_data = models.JSONField(_("Full Raw API Data"), default=dict, blank=True)

    class Meta:
        ordering = ["name"]
        verbose_name = _("Venue")
        verbose_name_plural = _("Venues")

    def __str__(self) -> str:
        return self.name
