"""Player model with normalized name, unified positions, and external provider IDs."""

from datetime import date

from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.core.models import AuditedModel, ExternalIdsMixin, SyncTrackedMixin
from apps.core.utils.names import normalize_name
from apps.teams.models import Team


class Player(AuditedModel, ExternalIdsMixin, SyncTrackedMixin):
    class PositionChoices(models.TextChoices):
        GK = "GK", _("حارس مرمى (GK)")
        DF = "DF", _("مدافع (DF)")
        MF = "MF", _("وسط (MF)")
        FW = "FW", _("مهاجم (FW)")

    name = models.CharField(_("Name"), max_length=160, db_index=True)
    name_ar = models.CharField(_("Arabic Name"), max_length=160, blank=True, db_index=True)
    short_name = models.CharField(_("Short Name"), max_length=80, blank=True)
    normalized_name = models.CharField(
        _("Normalized Name"), max_length=180, blank=True, db_index=True
    )
    team = models.ForeignKey(
        Team,
        verbose_name=_("Team"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="players",
    )
    position = models.CharField(
        _("Position"),
        max_length=4,
        choices=PositionChoices.choices,
        default=PositionChoices.MF,
        db_index=True,
    )
    shirt_number = models.PositiveSmallIntegerField(_("Shirt Number"), null=True, blank=True)
    nationality = models.CharField(_("Nationality ISO"), max_length=8, blank=True, db_index=True)
    birth_date = models.DateField(_("Birth Date"), null=True, blank=True)
    height = models.CharField(_("Height"), max_length=24, blank=True)
    weight = models.CharField(_("Weight"), max_length=24, blank=True)
    position_detail = models.CharField(_("Detailed Position"), max_length=80, blank=True)
    birth_location = models.CharField(_("Birth Location"), max_length=160, blank=True)
    preferred_foot = models.CharField(_("Preferred Foot"), max_length=32, blank=True)
    status = models.CharField(_("Player Status"), max_length=60, blank=True)
    signing_fee = models.CharField(_("Signing Fee"), max_length=80, blank=True)
    wage = models.CharField(_("Wage"), max_length=80, blank=True)
    agent = models.CharField(_("Agent"), max_length=120, blank=True)
    bio = models.TextField(_("Biography"), blank=True)
    photo = models.ImageField(_("Photo"), upload_to="players/", null=True, blank=True)
    thumb = models.URLField(_("External Photo URL"), max_length=300, blank=True)
    cutout_url = models.URLField(_("Cutout Photo URL"), max_length=300, blank=True)
    banner_url = models.URLField(_("Banner URL"), max_length=300, blank=True)
    social_links = models.JSONField(_("Social Links"), default=dict, blank=True)
    positions_detailed = models.JSONField(_("Detailed Positions"), default=list, blank=True)
    market_value = models.BigIntegerField(_("Market Value"), null=True, blank=True)
    market_value_currency = models.CharField(_("Market Currency"), max_length=8, blank=True)
    contract_until = models.DateField(_("Contract Until"), null=True, blank=True)
    injury_reason = models.CharField(_("Injury Reason"), max_length=160, blank=True)
    injury_status = models.CharField(_("Injury Status"), max_length=60, blank=True)
    injury_expected_return = models.DateField(_("Expected Return"), null=True, blank=True)
    season_stats = models.JSONField(_("Season Statistics"), default=dict, blank=True)
    transfers_history = models.JSONField(_("Transfers History"), default=list, blank=True)
    user_count = models.PositiveIntegerField(_("Followers Count"), null=True, blank=True)
    raw_api_data = models.JSONField(_("Full Raw API Data"), default=dict, blank=True)

    class Meta:
        ordering = ["name"]
        verbose_name = _("Player")
        verbose_name_plural = _("Players")

    def __str__(self) -> str:
        return self.name_ar or self.name

    @property
    def age(self) -> int | None:
        if not self.birth_date:
            return None
        today = date.today()
        return today.year - self.birth_date.year - (
            (today.month, today.day) < (self.birth_date.month, self.birth_date.day)
        )

    @property
    def avatar_url(self) -> str:
        """Best available player photo: uploaded -> cutout -> thumb -> API-Football CDN."""
        if self.photo:
            return self.photo.url
        if self.cutout_url:
            return self.cutout_url
        if self.thumb:
            return self.thumb
        if self.sofascore_id:
            return f"/dashboard/sync/sofa-img/player/{self.sofascore_id}/"
        if self.api_football_id:
            return f"https://media.api-sports.io/football/players/{self.api_football_id}.png"
        return ""

    def save(self, *args, **kwargs) -> None:
        self.normalized_name = normalize_name(self.name)
        super().save(*args, **kwargs)
