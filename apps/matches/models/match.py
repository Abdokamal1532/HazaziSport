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
    clock_display = models.CharField(_("Live Clock Display"), max_length=32, blank=True, default="")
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

    @property
    def penalty_summary(self) -> str:
        """Return shootout score & winner label if match had penalties (e.g. 'AP|4-3')."""
        clk = (self.clock_display or "").strip().upper()
        if "|" not in clk:
            return ""
        tag, scores = clk.split("|", 1)
        parts = scores.split("-")
        if len(parts) != 2 or not parts[0].isdigit() or not parts[1].isdigit():
            return ""
        ph, pa = int(parts[0]), int(parts[1])
        if tag == "PEN":
            return f"🎯 ركلات الترجيح: {ph} - {pa}"
        if tag == "AP":
            if ph > pa:
                return f"🏆 ركلات الترجيح ({ph} - {pa}) · الفائز: {self.home_team}"
            if pa > ph:
                return f"🏆 ركلات الترجيح ({ph} - {pa}) · الفائز: {self.away_team}"
            return f"🎯 ركلات الترجيح ({ph} - {pa})"
        return ""

    @property
    def clock_badge_text(self) -> str:
        """Human-friendly Arabic clock covering regular time, stoppage (+X), HT, ET, PEN, AET, AP & FT."""
        clk = (self.clock_display or "").strip().upper()
        base_tag = clk.split("|", 1)[0]
        if base_tag == "HT" or self.status == self.StatusChoices.HALFTIME:
            return "⏸️ استراحة ما بين الشوطين (45')"
        if base_tag in ("HT ET", "ET HT", "ET BREAK"):
            return "⏸️ استراحة الوقت الإضافي (105')"
        if base_tag in ("PEN", "PENS", "PENALTIES"):
            return self.penalty_summary or "🎯 ركلات الترجيح"
        if base_tag == "AP":
            return "🏁 انتهت بركلات الترجيح"
        if base_tag == "AET":
            return "🏁 انتهت بعد وقت إضافي"
        if base_tag in ("INT", "SUSP"):
            return "⚠️ متوقفة مؤقتاً"
        if base_tag == "FT" or self.status == self.StatusChoices.FINISHED:
            return "🏁 انتهت"
        if clk:
            base_digits = clk.replace("'", "").split("+")[0]
            base_num = int(base_digits) if base_digits.isdigit() else (self.minute or 0)
            if "+" in clk:
                label = "وقت إضافي" if base_num >= 91 else "وقت بدل ضائع"
                return f"{clk} · {label}"
            if base_num >= 91:
                return f"{clk} · وقت إضافي"
            return f"{clk} · مباشر"
        if self.is_live_now and self.minute:
            if self.minute >= 91:
                return f"{self.minute}' · وقت إضافي"
            return f"{self.minute}' · مباشر"
        return str(self.get_status_display())
