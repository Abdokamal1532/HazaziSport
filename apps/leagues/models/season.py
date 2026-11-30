"""Season model linked to a League."""

from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.core.models import AuditedModel
from apps.leagues.models.league import League


class Season(AuditedModel):
    league = models.ForeignKey(
        League, verbose_name=_("League"), on_delete=models.CASCADE, related_name="seasons"
    )
    label = models.CharField(_("Season Label"), max_length=32, db_index=True)
    start_date = models.DateField(_("Start Date"), null=True, blank=True)
    end_date = models.DateField(_("End Date"), null=True, blank=True)
    is_current = models.BooleanField(_("Current Season"), default=True, db_index=True)

    class Meta:
        ordering = ["-is_current", "-label"]
        unique_together = [("league", "label")]
        verbose_name = _("Season")
        verbose_name_plural = _("Seasons")

    def __str__(self) -> str:
        return f"{self.league} ({self.label})"
