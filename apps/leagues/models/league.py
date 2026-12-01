"""League model."""

import re

from django.db import models
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _

from apps.core.models import AuditedModel, ExternalIdsMixin, SyncTrackedMixin


def classify_league_category(name: str, name_ar: str = "") -> str:
    """Automatically classify any league/tournament into its 7 clean categories from EN+AR names."""
    text = f"{name or ''} {name_ar or ''}".lower()
    if any(k in text for k in ("women", "feminine", "feminin", "frauen", "damer", "سيدات", "نسائ")):
        return "women"
    if re.search(r"\bu[\s-]?(15|16|17|18|19|20|21|23)\b", text) or any(
        k in text for k in ("youth", "junior", "primavera", "reserve", "academy", "تحت ", "شباب", "ناشئ")
    ):
        return "youth"
    if any(
        k in text
        for k in (
            "world cup", "nations league", "afcon", "africa cup of nations", "asian cup",
            "european championship", "euro ", "copa america", "arab cup", "gold cup",
            "كأس العالم", "أمم أفريقيا", "أمم أوروبا", "دوري الأمم", "كأس آسيا", "كأس العرب",
        )
    ):
        return "national"
    if any(
        k in text
        for k in (
            "champions league", "europa", "conference league", "confederation cup",
            "libertadores", "sudamericana", "super cup", "club world",
            "أبطال أوروبا", "أبطال أفريقيا", "أبطال آسيا", "الدوري الأوروبي", "الكونفيدرالية", "السوبر الأوروبي", "السوبر الأفريقي",
        )
    ):
        return "continental"
    if any(k in text for k in ("cup", "copa", "coupe", "pokal", "coppa", "trophy", "shield", "كأس", "سوبر")):
        return "cup"
    if re.search(r"\b(2|ii|b|3|iii|c)\b", text) or any(
        k in text
        for k in (
            "championship", "league one", "league two", "serie b", "serie c", "ligue 2",
            "laliga 2", "la liga 2", "2. bundesliga", "segunda", "eerste", "division 2",
            "الدرجة الثانية", "دوري 2", "القسم الثاني", "الثانية", "الدرجة الأولى",
        )
    ):
        return "second_tier"
    return "first_tier"


class League(AuditedModel, ExternalIdsMixin, SyncTrackedMixin):
    class LeagueType(models.TextChoices):
        LEAGUE = "league", _("League")
        CUP = "cup", _("Cup")
        INTERNATIONAL = "international", _("International")

    class CategoryChoices(models.TextChoices):
        FIRST_TIER = "first_tier", _("الدوريات الممتازة")
        SECOND_TIER = "second_tier", _("الدرجة الثانية والأدنى")
        CUP = "cup", _("الكؤوس المحلية والسوبر")
        CONTINENTAL = "continental", _("البطولات القارية للأندية")
        NATIONAL = "national", _("بطولات المنتخبات")
        WOMEN = "women", _("كرة السيدات")
        YOUTH = "youth", _("الشباب والناشئين")

    name = models.CharField(_("Name"), max_length=160, db_index=True)
    name_ar = models.CharField(_("Arabic Name"), max_length=160, blank=True)
    slug = models.SlugField(_("Slug"), max_length=180, unique=True, blank=True)
    country = models.CharField(_("Country ISO"), max_length=8, blank=True, db_index=True)
    country_name = models.CharField(_("Country / Region"), max_length=80, blank=True)
    category = models.CharField(
        _("Category"),
        max_length=24,
        choices=CategoryChoices.choices,
        default=CategoryChoices.FIRST_TIER,
        db_index=True,
    )
    logo = models.ImageField(_("Logo"), upload_to="leagues/", null=True, blank=True)
    logo_url = models.URLField(_("External Logo URL"), max_length=300, blank=True)
    flag_url = models.URLField(_("Country Flag URL"), max_length=300, blank=True)
    banner_url = models.URLField(_("Banner URL"), max_length=300, blank=True)
    poster_url = models.URLField(_("Poster URL"), max_length=300, blank=True)
    trophy_url = models.URLField(_("Trophy URL"), max_length=300, blank=True)
    website = models.URLField(_("Website"), max_length=300, blank=True)
    description = models.TextField(_("Description"), blank=True)
    formed_year = models.PositiveSmallIntegerField(_("Formed Year"), null=True, blank=True)
    sofascore_season_id = models.CharField(_("SofaScore Season ID"), max_length=40, blank=True)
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
        if self.category == self.CategoryChoices.FIRST_TIER:
            self.category = classify_league_category(self.name, self.name_ar)
        if not self.slug:
            base = slugify(self.name) or "league"
            self.slug = base
            idx = 1
            while League.objects.filter(slug=self.slug).exclude(pk=self.pk).exists():
                idx += 1
                self.slug = f"{base}-{idx}"
        super().save(*args, **kwargs)
