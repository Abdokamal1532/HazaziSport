"""MediaAsset model for drag-and-drop WebP media library."""

from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.core.models import AuditedModel


class MediaAsset(AuditedModel):
    class FolderChoices(models.TextChoices):
        NEWS = "news", _("أخبار")
        MATCHES = "matches", _("مباريات")
        STADIUMS = "stadiums", _("ملاعب")
        ADS = "ads", _("إعلانات")
        PLAYERS = "players", _("لاعبون")

    title = models.CharField(_("Title"), max_length=180, db_index=True)
    file = models.ImageField(_("File"), upload_to="editorial/media/%Y/%m/")
    folder = models.CharField(
        _("Folder"), max_length=24, choices=FolderChoices.choices, default=FolderChoices.NEWS, db_index=True
    )
    alt_text = models.CharField(_("Alt Text"), max_length=220, blank=True)
    copyright_text = models.CharField(_("Copyright"), max_length=160, blank=True)
    tags = models.CharField(_("Tags"), max_length=240, blank=True)
    width = models.PositiveIntegerField(_("Width"), default=0)
    height = models.PositiveIntegerField(_("Height"), default=0)
    file_size_kb = models.PositiveIntegerField(_("Size (KB)"), default=0)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("Media Asset")
        verbose_name_plural = _("Media Assets")

    def __str__(self) -> str:
        return self.title
