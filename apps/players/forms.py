from django import forms
from django.utils.translation import gettext_lazy as _

from apps.players.models import Player
from apps.teams.models import Team


class PlayerForm(forms.ModelForm):
    birth_date = forms.DateField(
        label=_("تاريخ الميلاد"), required=False,
        widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date", "class": "input num"}),
    )
    contract_until = forms.DateField(
        label=_("نهاية العقد"), required=False,
        widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date", "class": "input num"}),
    )
    cutout_url = forms.CharField(label=_("رابط الصورة المفرّغة (Cutout)"), required=False, widget=forms.TextInput(attrs={"class": "input"}))
    thumb = forms.CharField(label=_("رابط الصورة المصغّرة (أو مسار محلي)"), required=False, widget=forms.TextInput(attrs={"class": "input"}))
    banner_url = forms.CharField(label=_("رابط صورة البانر"), required=False, widget=forms.TextInput(attrs={"class": "input"}))

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.fields["team"].queryset = Team.objects.only("id", "name", "name_ar").order_by("name")

    class Meta:
        model = Player
        fields = [
            "name", "name_ar", "short_name", "team",
            "position", "position_detail", "shirt_number", "nationality",
            "birth_date", "birth_location", "preferred_foot", "height", "weight",
            "market_value", "market_value_currency", "contract_until",
            "injury_status", "injury_reason", "status",
            "signing_fee", "wage", "agent",
            "photo", "cutout_url", "thumb", "banner_url", "bio",
        ]
        labels = {
            "name": _("الاسم (إنجليزي)"),
            "name_ar": _("الاسم (عربي)"),
            "short_name": _("الاسم المختصر"),
            "team": _("الفريق"),
            "position": _("المركز العام"),
            "position_detail": _("المركز التفصيلي"),
            "shirt_number": _("رقم القميص"),
            "nationality": _("الجنسية (رمز ISO)"),
            "birth_location": _("مكان الميلاد"),
            "preferred_foot": _("القدم المفضّلة"),
            "height": _("الطول"),
            "weight": _("الوزن"),
            "market_value": _("القيمة السوقية"),
            "market_value_currency": _("العملة (EUR / USD)"),
            "injury_status": _("حالة الإصابة"),
            "injury_reason": _("سبب الإصابة"),
            "status": _("الحالة (Active / Retired)"),
            "signing_fee": _("قيمة الصفقة"),
            "wage": _("الراتب"),
            "agent": _("وكيل الأعمال"),
            "photo": _("رفع صورة شخصية (WebP)"),
            "bio": _("النبذة التعريفية الكاملة"),
        }
        widgets = {
            "name": forms.TextInput(attrs={"class": "input"}),
            "name_ar": forms.TextInput(attrs={"class": "input"}),
            "short_name": forms.TextInput(attrs={"class": "input"}),
            "team": forms.Select(attrs={"class": "select"}),
            "position": forms.Select(attrs={"class": "select"}),
            "position_detail": forms.TextInput(attrs={"class": "input", "placeholder": "Centre-Forward / Goalkeeper"}),
            "shirt_number": forms.NumberInput(attrs={"class": "input num", "min": 1, "max": 99}),
            "nationality": forms.TextInput(attrs={"class": "input num", "placeholder": "SA / EG / GB / ES"}),
            "birth_location": forms.TextInput(attrs={"class": "input"}),
            "preferred_foot": forms.TextInput(attrs={"class": "input", "placeholder": "Right / Left"}),
            "height": forms.TextInput(attrs={"class": "input", "placeholder": "182 cm"}),
            "weight": forms.TextInput(attrs={"class": "input", "placeholder": "75 kg"}),
            "market_value": forms.NumberInput(attrs={"class": "input num"}),
            "market_value_currency": forms.TextInput(attrs={"class": "input num", "placeholder": "EUR"}),
            "injury_status": forms.TextInput(attrs={"class": "input"}),
            "injury_reason": forms.TextInput(attrs={"class": "input"}),
            "status": forms.TextInput(attrs={"class": "input", "placeholder": "Active"}),
            "signing_fee": forms.TextInput(attrs={"class": "input"}),
            "wage": forms.TextInput(attrs={"class": "input"}),
            "agent": forms.TextInput(attrs={"class": "input"}),
            "photo": forms.ClearableFileInput(attrs={"class": "input"}),
            "bio": forms.Textarea(attrs={"class": "input", "rows": 4}),
        }
