"""League model."""

from django.db import models
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _

from apps.core.models import AuditedModel, ExternalIdsMixin, SyncTrackedMixin


class League(AuditedModel, ExternalIdsMixin, SyncTrackedMixin):
    class LeagueType(models.TextChoices):
        LEAGUE = "league", _("League")
        CUP = "cup", _("Cup")
        INTERNATIONAL = "international", _("International")

    name = models.CharField(_("Name"), max_length=160, db_index=True)
    name_ar = models.CharField(_("Arabic Name"), max_length=160, blank=True)
    slug = models.SlugField(_("Slug"), max_length=180, unique=True, blank=True)
    country = models.CharField(_("Country ISO"), max_length=8, blank=True, db_index=True)
    logo = models.ImageField(_("Logo"), upload_to="leagues/", null=True, blank=True)
    logo_url = models.URLField(_("External Logo URL"), max_length=300, blank=True)
    flag_url = models.URLField(_("Country Flag URL"), max_length=300, blank=True)
    banner_url = models.URLField(_("Banner URL"), max_length=300, blank=True)
    poster_url = models.URLField(_("Poster URL"), max_length=300, blank=True)
    trophy_url = models.URLField(_("Trophy URL"), max_length=300, blank=True)
    website = models.URLField(_("Website"), max_length=300, blank=True)
    description = models.TextField(_("Description"), blank=True)
    formed_year = models.PositiveSmallIntegerField(_("Formed Year"), null=True, blank=True)
    fanart_urls = models.JSONField(_("Fanart URLs"), default=list, blank=True)
    social_links = models.JSONField(_("Social Links"), default=dict, blank=True)
    raw_api_data = models.JSONField(_("Full Raw API Data"), default=dict, blank=True)
    type = models.CharField(
        _("Type"), max_length=20, choices=LeagueType.choices, default=LeagueType.LEAGUE
    )
    is_active = models.BooleanField(_("Active"), default=True, db_index=True)
    is_featured = models.BooleanField(_("Featured"), default=False, db_index=True)

    class Meta:
        ordering = ["-is_featured", "name"]
        verbose_name = _("League")
        verbose_name_plural = _("Leagues")

    def __str__(self) -> str:
        return self.name_ar or self.name

    def save(self, *args, **kwargs) -> None:
        if not self.slug:
            base = slugify(self.name) or "league"
            self.slug = base
            idx = 1
            while League.objects.filter(slug=self.slug).exclude(pk=self.pk).exists():
                idx += 1
                self.slug = f"{base}-{idx}"
        super().save(*args, **kwargs)
