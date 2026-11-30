from django import forms
from django.utils.translation import gettext_lazy as _


class ManualStandingEditForm(forms.Form):
    points = forms.IntegerField(min_value=0, label=_("النقاط"), widget=forms.NumberInput(attrs={"class": "input num"}))
    goal_diff = forms.IntegerField(label=_("فارق الأهداف"), widget=forms.NumberInput(attrs={"class": "input num"}))
    reason = forms.CharField(
        max_length=255, required=True, label=_("سبب التعديل اليدوي"),
        widget=forms.TextInput(attrs={"class": "input", "placeholder": _("مثال: قرار لجنة الانضباط")}),
    )
