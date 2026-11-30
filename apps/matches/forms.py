from django import forms
from django.utils.translation import gettext_lazy as _

from apps.matches.models import Match


class MatchForm(forms.ModelForm):
    class Meta:
        model = Match
        fields = [
            "league", "season", "round", "home_team", "away_team",
            "kickoff_at", "status", "minute", "home_score", "away_score",
            "venue", "referee", "is_featured",
        ]
        widgets = {
            "league": forms.Select(attrs={"class": "select"}),
            "season": forms.Select(attrs={"class": "select"}),
            "round": forms.TextInput(attrs={"class": "input"}),
            "home_team": forms.Select(attrs={"class": "select"}),
            "away_team": forms.Select(attrs={"class": "select"}),
            "kickoff_at": forms.DateTimeInput(attrs={"type": "datetime-local", "class": "input num"}),
            "status": forms.Select(attrs={"class": "select"}),
            "minute": forms.NumberInput(attrs={"class": "input num", "min": 0, "max": 130}),
            "home_score": forms.NumberInput(attrs={"class": "input num", "min": 0}),
            "away_score": forms.NumberInput(attrs={"class": "input num", "min": 0}),
            "venue": forms.Select(attrs={"class": "select"}),
            "referee": forms.TextInput(attrs={"class": "input"}),
            "is_featured": forms.CheckboxInput(attrs={"class": "checkbox"}),
        }

    def clean(self) -> dict:
        cleaned = super().clean()
        if cleaned.get("home_team") and cleaned.get("home_team") == cleaned.get("away_team"):
            raise forms.ValidationError(_("لا يمكن اختيار نفس الفريق كمضيف وضيف."))
        return cleaned
