from django import forms
from django.utils.translation import gettext_lazy as _

from apps.leagues.models import League, Season
from apps.matches.models import Match
from apps.teams.models import Team, Venue


class MatchForm(forms.ModelForm):
    kickoff_at = forms.DateTimeField(
        label=_("موعد المباراة (UTC)"),
        input_formats=["%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"],
        widget=forms.DateTimeInput(format="%Y-%m-%dT%H:%M", attrs={"type": "datetime-local", "class": "input num"}),
    )

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.fields["league"].queryset = League.objects.only("id", "name", "name_ar").order_by("name")
        self.fields["season"].queryset = (
            Season.objects.select_related("league")
            .only("id", "label", "is_current", "league__id", "league__name", "league__name_ar")
            .order_by("-is_current", "league__name", "-label")
        )
        teams_qs = Team.objects.only("id", "name", "name_ar").order_by("name")
        self.fields["home_team"].queryset = teams_qs
        self.fields["away_team"].queryset = teams_qs
        self.fields["venue"].queryset = Venue.objects.only("id", "name").order_by("name")

    class Meta:
        model = Match
        fields = [
            "league", "season", "round", "home_team", "away_team",
            "kickoff_at", "status", "minute", "clock_display",
            "home_score", "away_score", "venue", "referee",
            "is_featured", "is_hidden",
        ]
        labels = {
            "league": _("الدوري / البطولة"),
            "season": _("الموسم"),
            "round": _("الجولة"),
            "home_team": _("الفريق المضيف"),
            "away_team": _("الفريق الضيف"),
            "status": _("حالة المباراة"),
            "minute": _("الدقيقة"),
            "clock_display": _("نص الساعة الحية (مثل 45+2' / HT / AP|4-3)"),
            "home_score": _("أهداف المضيف"),
            "away_score": _("أهداف الضيف"),
            "venue": _("الملعب"),
            "referee": _("الحكم"),
            "is_featured": _("تثبيت كمباراة مميّزة"),
            "is_hidden": _("إخفاء من الموقع"),
        }
        widgets = {
            "league": forms.Select(attrs={"class": "select"}),
            "season": forms.Select(attrs={"class": "select"}),
            "round": forms.TextInput(attrs={"class": "input"}),
            "home_team": forms.Select(attrs={"class": "select"}),
            "away_team": forms.Select(attrs={"class": "select"}),
            "status": forms.Select(attrs={"class": "select"}),
            "minute": forms.NumberInput(attrs={"class": "input num", "min": 0, "max": 130}),
            "clock_display": forms.TextInput(attrs={"class": "input num", "placeholder": "45+2' / HT / FT / AP|4-3"}),
            "home_score": forms.NumberInput(attrs={"class": "input num", "min": 0}),
            "away_score": forms.NumberInput(attrs={"class": "input num", "min": 0}),
            "venue": forms.Select(attrs={"class": "select"}),
            "referee": forms.TextInput(attrs={"class": "input"}),
            "is_featured": forms.CheckboxInput(attrs={"class": "checkbox"}),
            "is_hidden": forms.CheckboxInput(attrs={"class": "checkbox"}),
        }

    def clean(self) -> dict:
        cleaned = super().clean()
        if cleaned.get("home_team") and cleaned.get("home_team") == cleaned.get("away_team"):
            raise forms.ValidationError(_("لا يمكن اختيار نفس الفريق كمضيف وضيف."))
        return cleaned
