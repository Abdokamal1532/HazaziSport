from django import forms
from django.utils.translation import gettext_lazy as _

from apps.teams.models import Team


class TeamForm(forms.ModelForm):
    primary_color_hex = forms.CharField(
        label=_("اللون الأساسي"), required=False, initial="#1D4ED8",
        widget=forms.TextInput(attrs={"type": "color", "class": "input", "style": "height:42px;padding:4px"}),
    )

    class Meta:
        model = Team
        fields = [
            "name", "name_ar", "short_name", "country", "founded", "coach_name",
            "venue", "logo", "logo_url", "jersey_url", "banner_url",
            "website", "address", "club_colors", "is_featured",
        ]
        widgets = {
            "name": forms.TextInput(attrs={"class": "input"}),
            "name_ar": forms.TextInput(attrs={"class": "input"}),
            "short_name": forms.TextInput(attrs={"class": "input num"}),
            "country": forms.TextInput(attrs={"class": "input num", "placeholder": "SA / EG / GB / ES"}),
            "founded": forms.NumberInput(attrs={"class": "input num"}),
            "coach_name": forms.TextInput(attrs={"class": "input"}),
            "venue": forms.Select(attrs={"class": "select"}),
            "logo": forms.ClearableFileInput(attrs={"class": "input"}),
            "logo_url": forms.URLInput(attrs={"class": "input", "placeholder": "https://..."}),
            "jersey_url": forms.URLInput(attrs={"class": "input", "placeholder": "https://..."}),
            "banner_url": forms.URLInput(attrs={"class": "input", "placeholder": "https://..."}),
            "website": forms.URLInput(attrs={"class": "input", "placeholder": "https://..."}),
            "address": forms.TextInput(attrs={"class": "input"}),
            "club_colors": forms.TextInput(attrs={"class": "input", "placeholder": "Red / White"}),
            "is_featured": forms.CheckboxInput(attrs={"class": "checkbox"}),
        }


class TeamMergeForm(forms.Form):
    source_team = forms.ModelChoiceField(
        queryset=Team.objects.all(), label=_("الفريق المكرر (سيُدمج ويُحذف)"),
        widget=forms.Select(attrs={"class": "select"}),
    )
    target_team = forms.ModelChoiceField(
        queryset=Team.objects.all(), label=_("الفريق الأساسي (سيبقى)"),
        widget=forms.Select(attrs={"class": "select"}),
    )

    def clean(self) -> dict:
        cleaned = super().clean()
        if cleaned.get("source_team") and cleaned.get("source_team") == cleaned.get("target_team"):
            raise forms.ValidationError(_("يجب اختيار فريقين مختلفين للدمج."))
        return cleaned
