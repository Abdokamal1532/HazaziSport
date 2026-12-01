"""Core Match model."""

from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.core.models import AuditedModel, ExternalIdsMixin, SyncTrackedMixin
from apps.leagues.models import League, Season
from apps.teams.models import Team, Venue


class Match(AuditedModel, ExternalIdsMixin, SyncTrackedMixin):
    class StatusChoices(models.TextChoices):
        SCHEDULED = "scheduled", _("قادمة")
        LIVE = "live", _("مباشر")
        HALFTIME = "halftime", _("استراحة")
        FINISHED = "finished", _("انتهت")
        POSTPONED = "postponed", _("مؤجلة")
        CANCELLED = "cancelled", _("ملغاة")

    league = models.ForeignKey(
        League, verbose_name=_("League"), on_delete=models.CASCADE, related_name="matches"
    )
    season = models.ForeignKey(
        Season, verbose_name=_("Season"), on_delete=models.SET_NULL, null=True, blank=True, related_name="matches"
    )
    round = models.CharField(_("Round"), max_length=64, blank=True)
    home_team = models.ForeignKey(
        Team, verbose_name=_("Home Team"), on_delete=models.CASCADE, related_name="home_matches"
    )
    away_team = models.ForeignKey(
        Team, verbose_name=_("Away Team"), on_delete=models.CASCADE, related_name="away_matches"
    )
    kickoff_at = models.DateTimeField(_("Kickoff (UTC)"), db_index=True)
    status = models.CharField(
        _("Status"), max_length=16, choices=StatusChoices.choices, default=StatusChoices.SCHEDULED, db_index=True
    )
    minute = models.PositiveSmallIntegerField(_("Minute"), null=True, blank=True)
    home_score = models.PositiveSmallIntegerField(_("Home Score"), null=True, blank=True)
    away_score = models.PositiveSmallIntegerField(_("Away Score"), null=True, blank=True)
    venue = models.ForeignKey(
        Venue, verbose_name=_("Venue"), on_delete=models.SET_NULL, null=True, blank=True, related_name="matches"
    )
    referee = models.CharField(_("Referee"), max_length=140, blank=True)
    stats = models.JSONField(_("Match Statistics"), default=list, blank=True)
    period_stats = models.JSONField(_("Per-Period Statistics"), default=dict, blank=True)
    momentum_graph = models.JSONField(_("Momentum Graph"), default=dict, blank=True)
    player_heatmaps = models.JSONField(_("Player Heatmaps"), default=dict, blank=True)
    has_lineups = models.BooleanField(_("Has Lineups"), default=False, db_index=True)
    lineups_updated_at = models.DateTimeField(_("Lineups Updated At"), null=True, blank=True)
    is_featured = models.BooleanField(_("Featured"), default=False, db_index=True)
    is_hidden = models.BooleanField(_("Hidden on Site"), default=False, db_index=True)

    class Meta:
        ordering = ["-kickoff_at"]
        verbose_name = _("Match")
        verbose_name_plural = _("Matches")

    def __str__(self) -> str:
        return f"{self.home_team} vs {self.away_team}"

    @property
    def is_live_now(self) -> bool:
        return self.status in (self.StatusChoices.LIVE, self.StatusChoices.HALFTIME)
