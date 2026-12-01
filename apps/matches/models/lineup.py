"""Lineup, LineupPlayer, and LineupChange models."""

from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.models import TimeStampedModel
from apps.matches.models.match import Match
from apps.players.models import Player
from apps.teams.models import Team


class Lineup(TimeStampedModel):
    match = models.ForeignKey(Match, on_delete=models.CASCADE, related_name="lineups")
    team = models.ForeignKey(Team, on_delete=models.CASCADE, related_name="lineups")
    formation = models.CharField(_("Formation"), max_length=24, blank=True)
    coach_name = models.CharField(_("Coach"), max_length=140, blank=True)
    is_confirmed = models.BooleanField(_("Confirmed"), default=False)
    fetched_at = models.DateTimeField(_("Fetched at"), default=timezone.now)

    class Meta:
        unique_together = [("match", "team")]

    def __str__(self) -> str:
        return f"{self.team} ({self.formation})"


class LineupPlayer(models.Model):
    class RoleChoices(models.TextChoices):
        STARTER = "starter", _("أساسي")
        BENCH = "bench", _("احتياط")

    lineup = models.ForeignKey(Lineup, on_delete=models.CASCADE, related_name="players")
    player = models.ForeignKey(Player, on_delete=models.CASCADE, related_name="lineup_appearances")
    shirt_number = models.PositiveSmallIntegerField(null=True, blank=True)
    position = models.CharField(max_length=8, blank=True)
    role = models.CharField(max_length=10, choices=RoleChoices.choices, default=RoleChoices.STARTER)
    grid_row = models.PositiveSmallIntegerField(null=True, blank=True)
    grid_col = models.PositiveSmallIntegerField(null=True, blank=True)
    subbed_in_minute = models.PositiveSmallIntegerField(null=True, blank=True)
    subbed_out_minute = models.PositiveSmallIntegerField(null=True, blank=True)
    rating = models.FloatField(_("Live Rating"), null=True, blank=True)

    class Meta:
        ordering = ["role", "grid_row", "grid_col", "shirt_number"]


class LineupChange(models.Model):
    class FieldChoices(models.TextChoices):
        FORMATION = "formation", _("الخطة")
        PLAYER = "player", _("تبديل لاعب")

    match = models.ForeignKey(Match, on_delete=models.CASCADE, related_name="lineup_changes")
    team = models.ForeignKey(Team, on_delete=models.CASCADE, related_name="lineup_changes")
    field = models.CharField(max_length=16, choices=FieldChoices.choices)
    old_value = models.CharField(max_length=160, blank=True)
    new_value = models.CharField(max_length=160, blank=True)
    detected_at = models.DateTimeField(default=timezone.now)
    minute = models.PositiveSmallIntegerField(null=True, blank=True)

    class Meta:
        ordering = ["minute", "detected_at"]
