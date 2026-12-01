"""MatchEvent model with idempotent source_event_key."""

from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.matches.models.match import Match
from apps.players.models import Player
from apps.teams.models import Team


class MatchEvent(models.Model):
    class EventType(models.TextChoices):
        GOAL = "goal", _("هدف")
        OWN_GOAL = "own_goal", _("هدف عكسي")
        PENALTY = "penalty", _("ركلة جزاء")
        YELLOW = "yellow", _("بطاقة صفراء")
        RED = "red", _("بطاقة حمراء")
        SUBST = "subst", _("تبديل")
        VAR = "var", "VAR"
        KICKOFF = "kickoff", _("بداية الشوط")
        HALFTIME = "halftime", _("استراحة")
        FULLTIME = "fulltime", _("نهاية المباراة")
        DELAY = "delay", _("توقف / إصابة")
        OTHER = "other", _("حدث")

    match = models.ForeignKey(Match, on_delete=models.CASCADE, related_name="events")
    minute = models.PositiveSmallIntegerField(_("Minute"), db_index=True)
    extra_minute = models.PositiveSmallIntegerField(_("Extra Minute"), null=True, blank=True)
    type = models.CharField(_("Type"), max_length=16, choices=EventType.choices, db_index=True)
    detail = models.CharField(_("Detail"), max_length=200, blank=True)
    team = models.ForeignKey(Team, on_delete=models.CASCADE, related_name="match_events")
    player = models.ForeignKey(
        Player, on_delete=models.SET_NULL, null=True, blank=True, related_name="events_primary"
    )
    related_player = models.ForeignKey(
        Player, on_delete=models.SET_NULL, null=True, blank=True, related_name="events_related"
    )
    source_event_key = models.CharField(max_length=120, unique=True, null=True, blank=True)

    class Meta:
        ordering = ["minute", "extra_minute", "id"]
        verbose_name = _("Match Event")
        verbose_name_plural = _("Match Events")

    def __str__(self) -> str:
        return f"{self.minute}' {self.get_type_display()} ({self.match_id})"
