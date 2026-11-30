"""Standing row model for a team within a season."""

from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.core.models import AuditedModel, SyncTrackedMixin
from apps.leagues.models.season import Season
from apps.teams.models import Team


class Standing(AuditedModel, SyncTrackedMixin):
    class ZoneChoices(models.TextChoices):
        UCL = "ucl", _("Champions League")
        UEL = "uel", _("Continental Cup")
        MID = "mid", _("Mid-Table")
        RELEGATION = "rel", _("Relegation")

    season = models.ForeignKey(
        Season, verbose_name=_("Season"), on_delete=models.CASCADE, related_name="standings"
    )
    team = models.ForeignKey(
        Team, verbose_name=_("Team"), on_delete=models.CASCADE, related_name="standings"
    )
    rank = models.PositiveSmallIntegerField(_("Rank"), default=1, db_index=True)
    played = models.PositiveSmallIntegerField(_("Played"), default=0)
    won = models.PositiveSmallIntegerField(_("Won"), default=0)
    drawn = models.PositiveSmallIntegerField(_("Drawn"), default=0)
    lost = models.PositiveSmallIntegerField(_("Lost"), default=0)
    goals_for = models.PositiveSmallIntegerField(_("Goals For"), default=0)
    goals_against = models.PositiveSmallIntegerField(_("Goals Against"), default=0)
    goal_diff = models.SmallIntegerField(_("Goal Difference"), default=0)
    points = models.PositiveSmallIntegerField(_("Points"), default=0, db_index=True)
    form = models.CharField(_("Last 5 Form"), max_length=10, blank=True)
    zone = models.CharField(
        _("Zone"), max_length=12, choices=ZoneChoices.choices, default=ZoneChoices.MID
    )
    manual_edit_reason = models.CharField(_("Manual Edit Reason"), max_length=255, blank=True)

    class Meta:
        ordering = ["rank", "-points", "-goal_diff"]
        unique_together = [("season", "team")]
        verbose_name = _("Standing")
        verbose_name_plural = _("Standings")

    def __str__(self) -> str:
        return f"#{self.rank} {self.team} ({self.points} pts)"
