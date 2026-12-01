from django import forms
from django.utils.translation import gettext_lazy as _

from apps.leagues.models import League


class ManualStandingEditForm(forms.Form):
    points = forms.IntegerField(min_value=0, label=_("النقاط"), widget=forms.NumberInput(attrs={"class": "input num"}))
    goal_diff = forms.IntegerField(label=_("فارق الأهداف"), widget=forms.NumberInput(attrs={"class": "input num"}))
    reason = forms.CharField(
        max_length=255, required=True, label=_("سبب التعديل اليدوي"),
        widget=forms.TextInput(attrs={"class": "input", "placeholder": _("مثال: قرار لجنة الانضباط")}),
    )


class LeagueForm(forms.ModelForm):
    logo_url = forms.CharField(label=_("رابط الشعار (أو مسار محلي)"), required=False, widget=forms.TextInput(attrs={"class": "input"}))

    class Meta:
        model = League
        fields = [
            "name", "name_ar", "country", "country_name",
            "category", "logo", "logo_url", "description",
            "is_active", "is_featured",
        ]
        labels = {
            "name": _("اسم الدوري (إنجليزي)"),
            "name_ar": _("اسم الدوري (عربي)"),
            "country": _("رمز الدولة (SA / EG / GB)"),
            "country_name": _("اسم الدولة / المنطقة"),
            "category": _("التصنيف"),
            "logo": _("رفع شعار جديد"),
            "description": _("وصف البطولة"),
            "is_active": _("مفعّل على الموقع"),
            "is_featured": _("بطولة مميّزة"),
        }
        widgets = {
            "name": forms.TextInput(attrs={"class": "input"}),
            "name_ar": forms.TextInput(attrs={"class": "input"}),
            "country": forms.TextInput(attrs={"class": "input num"}),
            "country_name": forms.TextInput(attrs={"class": "input"}),
            "category": forms.Select(attrs={"class": "select"}),
            "logo": forms.ClearableFileInput(attrs={"class": "input"}),
            "description": forms.Textarea(attrs={"class": "input", "rows": 3}),
            "is_active": forms.CheckboxInput(attrs={"class": "checkbox"}),
            "is_featured": forms.CheckboxInput(attrs={"class": "checkbox"}),
        }
