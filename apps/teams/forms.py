from django import forms
from django.utils.translation import gettext_lazy as _

from apps.teams.models import Team, Venue


class TeamForm(forms.ModelForm):
    primary_color_hex = forms.CharField(
        label=_("اللون الأساسي"), required=False, initial="#1D4ED8",
        widget=forms.TextInput(attrs={"type": "color", "class": "input", "style": "height:42px;padding:4px"}),
    )
    logo_url = forms.CharField(label=_("رابط الشعار (أو مسار محلي)"), required=False, widget=forms.TextInput(attrs={"class": "input", "placeholder": "https://... أو /dashboard/sync/sofa-img/..."}))
    jersey_url = forms.CharField(label=_("رابط القميص"), required=False, widget=forms.TextInput(attrs={"class": "input"}))
    banner_url = forms.CharField(label=_("رابط البانر"), required=False, widget=forms.TextInput(attrs={"class": "input"}))

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.fields["venue"].queryset = Venue.objects.only("id", "name").order_by("name")
        if self.instance and self.instance.pk and self.instance.primary_color:
            self.fields["primary_color_hex"].initial = self.instance.primary_color

    class Meta:
        model = Team
        fields = [
            "name", "name_ar", "short_name", "country", "founded",
            "coach_name", "coach_name_ar", "venue", "primary_color_hex",
            "logo", "logo_url", "jersey_url", "banner_url",
            "website", "address", "club_colors", "description", "is_featured",
        ]
        labels = {
            "name": _("الاسم (إنجليزي)"),
            "name_ar": _("الاسم (عربي)"),
            "short_name": _("الاختصار (3 حروف)"),
            "country": _("رمز الدولة (SA / EG / GB)"),
            "founded": _("سنة التأسيس"),
            "coach_name": _("المدرب (إنجليزي)"),
            "coach_name_ar": _("المدرب (عربي)"),
            "venue": _("الملعب"),
            "logo": _("رفع شعار جديد"),
            "website": _("الموقع الرسمي"),
            "address": _("العنوان"),
            "club_colors": _("ألوان النادي"),
            "description": _("وصف النادي"),
            "is_featured": _("تثبيت كنادي مميّز"),
        }
        widgets = {
            "name": forms.TextInput(attrs={"class": "input"}),
            "name_ar": forms.TextInput(attrs={"class": "input"}),
            "short_name": forms.TextInput(attrs={"class": "input num"}),
            "country": forms.TextInput(attrs={"class": "input num", "placeholder": "SA / EG / GB / ES"}),
            "founded": forms.NumberInput(attrs={"class": "input num"}),
            "coach_name": forms.TextInput(attrs={"class": "input"}),
            "coach_name_ar": forms.TextInput(attrs={"class": "input"}),
            "venue": forms.Select(attrs={"class": "select"}),
            "logo": forms.ClearableFileInput(attrs={"class": "input"}),
            "website": forms.TextInput(attrs={"class": "input", "placeholder": "https://..."}),
            "address": forms.TextInput(attrs={"class": "input"}),
            "club_colors": forms.TextInput(attrs={"class": "input", "placeholder": "Red / White"}),
            "description": forms.Textarea(attrs={"class": "input", "rows": 3}),
            "is_featured": forms.CheckboxInput(attrs={"class": "checkbox"}),
        }


class TeamMergeForm(forms.Form):
    source_team = forms.ModelChoiceField(
        queryset=Team.objects.only("id", "name", "name_ar").order_by("name"),
        label=_("الفريق المكرر (سيُدمج ويُحذف)"),
        widget=forms.Select(attrs={"class": "select"}),
    )
    target_team = forms.ModelChoiceField(
        queryset=Team.objects.only("id", "name", "name_ar").order_by("name"),
        label=_("الفريق الأساسي (سيبقى)"),
        widget=forms.Select(attrs={"class": "select"}),
    )

    def clean(self) -> dict:
        cleaned = super().clean()
        if cleaned.get("source_team") and cleaned.get("source_team") == cleaned.get("target_team"):
            raise forms.ValidationError(_("يجب اختيار فريقين مختلفين للدمج."))
        return cleaned
