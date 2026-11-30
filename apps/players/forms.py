from django import forms
from django.utils.translation import gettext_lazy as _

from apps.players.models import Player


class PlayerForm(forms.ModelForm):
    class Meta:
        model = Player
        fields = [
            "name",
            "name_ar",
            "team",
            "position",
            "position_detail",
            "shirt_number",
            "nationality",
            "birth_date",
            "birth_location",
            "preferred_foot",
            "height",
            "weight",
            "status",
            "signing_fee",
            "wage",
            "agent",
            "photo",
            "cutout_url",
            "thumb",
            "banner_url",
            "bio",
        ]
        labels = {
            "name": _("الاسم (إنجليزي)"),
            "name_ar": _("الاسم (عربي)"),
            "team": _("الفريق"),
            "position": _("المركز العام"),
            "position_detail": _("المركز التفصيلي (مثل Left Winger)"),
            "shirt_number": _("رقم القميص"),
            "nationality": _("الجنسية (رمز ISO)"),
            "birth_date": _("تاريخ الميلاد"),
            "birth_location": _("مكان الميلاد"),
            "preferred_foot": _("القدم المفضّلة"),
            "height": _("الطول"),
            "weight": _("الوزن"),
            "status": _("الحالة (Active / Retired)"),
            "signing_fee": _("قيمة الصفقة"),
            "wage": _("الراتب"),
            "agent": _("وكيل الأعمال"),
            "photo": _("رفع صورة شخصية (WebP)"),
            "cutout_url": _("رابط الصورة المفرّغة (Cutout URL)"),
            "thumb": _("رابط الصورة الخارجية (Thumb URL)"),
            "banner_url": _("رابط صورة البانر (Banner URL)"),
            "bio": _("النبذة التعريفية الكاملة"),
        }
        widgets = {
            "name": forms.TextInput(attrs={"class": "input"}),
            "name_ar": forms.TextInput(attrs={"class": "input"}),
            "team": forms.Select(attrs={"class": "select"}),
            "position": forms.Select(attrs={"class": "select"}),
            "position_detail": forms.TextInput(attrs={"class": "input", "placeholder": "Centre-Forward / Goalkeeper"}),
            "shirt_number": forms.NumberInput(attrs={"class": "input num", "min": 1, "max": 99}),
            "nationality": forms.TextInput(attrs={"class": "input num", "placeholder": "SA / EG / GB / ES"}),
            "birth_date": forms.DateInput(attrs={"type": "date", "class": "input num"}),
            "birth_location": forms.TextInput(attrs={"class": "input", "placeholder": "London, England"}),
            "preferred_foot": forms.TextInput(attrs={"class": "input", "placeholder": "Right / Left"}),
            "height": forms.TextInput(attrs={"class": "input", "placeholder": "182 cm"}),
            "weight": forms.TextInput(attrs={"class": "input", "placeholder": "75 kg"}),
            "status": forms.TextInput(attrs={"class": "input", "placeholder": "Active"}),
            "signing_fee": forms.TextInput(attrs={"class": "input"}),
            "wage": forms.TextInput(attrs={"class": "input"}),
            "agent": forms.TextInput(attrs={"class": "input"}),
            "photo": forms.ClearableFileInput(attrs={"class": "input"}),
            "cutout_url": forms.URLInput(attrs={"class": "input", "placeholder": "https://..."}),
            "thumb": forms.URLInput(attrs={"class": "input", "placeholder": "https://..."}),
            "banner_url": forms.URLInput(attrs={"class": "input", "placeholder": "https://..."}),
            "bio": forms.Textarea(attrs={"class": "input", "rows": 4}),
        }
