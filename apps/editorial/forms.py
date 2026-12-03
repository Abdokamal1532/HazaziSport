"""Clean, lightweight forms for News Editor (with multi-block + async pickers), Ads & Media."""

import json

from django import forms
from django.utils.translation import gettext_lazy as _

from apps.editorial.models import AdCampaign, AdGlobalSettings, Article, MediaAsset
from apps.editorial.services import get_site_page_choices

_DT_FORMATS = ["%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"]


def _dt_field(label: str) -> forms.DateTimeField:
    return forms.DateTimeField(
        label=label,
        required=False,
        input_formats=_DT_FORMATS,
        widget=forms.DateTimeInput(format="%Y-%m-%dT%H:%M", attrs={"type": "datetime-local", "class": "input num"}),
    )


def _parse_json_list(raw: str) -> list[dict]:
    if not raw or not raw.strip():
        return []
    try:
        data = json.loads(raw)
        if isinstance(data, list):
            return [item for item in data if isinstance(item, dict)]
    except (ValueError, TypeError):
        pass
    return []


class ArticleForm(forms.ModelForm):
    published_at = _dt_field(_("موعد النشر / الجدولة"))
    homepage_until = _dt_field(_("يبقى في الصفحة الرئيسية حتى"))
    breaking_until = _dt_field(_("يبقى خبر عاجل حتى"))
    expires_at = _dt_field(_("أرشفة تلقائية في (اختياري)"))
    blocks_json = forms.CharField(required=False, widget=forms.HiddenInput(attrs={"id": "id_blocks_json"}))
    gallery_json = forms.CharField(required=False, widget=forms.HiddenInput(attrs={"id": "id_gallery_json"}))
    leagues_ids = forms.CharField(required=False, widget=forms.HiddenInput(attrs={"id": "id_leagues_ids"}))
    teams_ids = forms.CharField(required=False, widget=forms.HiddenInput(attrs={"id": "id_teams_ids"}))
    players_ids = forms.CharField(required=False, widget=forms.HiddenInput(attrs={"id": "id_players_ids"}))
    matches_ids = forms.CharField(required=False, widget=forms.HiddenInput(attrs={"id": "id_matches_ids"}))

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.fields["pin_order"].required = False
        if not (self.instance and self.instance.pk):
            self.fields["status"].initial = Article.StatusChoices.PUBLISHED
        else:
            for attr, fk_attr, field_name in (
                ("leagues", "league_id", "leagues_ids"),
                ("teams", "team_id", "teams_ids"),
                ("players", "player_id", "players_ids"),
                ("matches", "match_id", "matches_ids"),
            ):
                ids = list(getattr(self.instance, attr).values_list("pk", flat=True))
                fk_val = getattr(self.instance, fk_attr, None)
                if fk_val and fk_val not in ids:
                    ids.insert(0, fk_val)
                self.fields[field_name].initial = ",".join(str(i) for i in ids)

    def clean_pin_order(self) -> int:
        val = self.cleaned_data.get("pin_order")
        return 0 if val in (None, "") else val

    class Meta:
        model = Article
        fields = [
            "title", "subtitle", "slug", "excerpt", "body",
            "category", "status", "tags",
            "published_at", "homepage_until", "expires_at",
            "is_breaking", "breaking_until", "is_pinned", "pin_order",
            "cover_media", "cover_image", "image_alt", "image_credit",
            "focus_keyword", "meta_title", "meta_description",
        ]
        widgets = {
            "title": forms.TextInput(attrs={"class": "input ed-title-input", "placeholder": "اكتب عنواناً رياضياً جذاباً للخبر..."}),
            "subtitle": forms.TextInput(attrs={"class": "input", "placeholder": "عنوان فرعي مختصر (اختياري)"}),
            "slug": forms.TextInput(attrs={"class": "input num", "dir": "ltr", "placeholder": "يتولد تلقائياً عند تركه فارغاً"}),
            "excerpt": forms.Textarea(attrs={"class": "input", "rows": 2, "placeholder": "ملخص يظهر في بطاقة الخبر ومشاركات السوشيال..."}),
            "body": forms.HiddenInput(attrs={"id": "id_body"}),
            "category": forms.Select(attrs={"class": "select"}),
            "status": forms.Select(attrs={"class": "select"}),
            "tags": forms.TextInput(attrs={"class": "input", "placeholder": "الهلال, النصر, دوري روشن"}),
            "is_breaking": forms.CheckboxInput(attrs={"class": "toggle-input"}),
            "is_pinned": forms.CheckboxInput(attrs={"class": "toggle-input"}),
            "pin_order": forms.NumberInput(attrs={"class": "input num", "min": 0, "max": 99}),
            "cover_media": forms.HiddenInput(attrs={"id": "id_cover_media"}),
            "cover_image": forms.ClearableFileInput(attrs={"class": "ed-file-hidden", "accept": "image/*"}),
            "image_alt": forms.TextInput(attrs={"class": "input", "placeholder": "وصف الصورة البديل (Alt)"}),
            "image_credit": forms.TextInput(attrs={"class": "input", "placeholder": "عدسة هزازي سبورت"}),
            "focus_keyword": forms.TextInput(attrs={"class": "input", "placeholder": "الكلمة المفتاحية الرئيسية"}),
            "meta_title": forms.TextInput(attrs={"class": "input", "placeholder": "عنوان الظهور في جوجل"}),
            "meta_description": forms.TextInput(attrs={"class": "input", "placeholder": "وصف الظهور في جوجل"}),
        }

    def clean(self) -> dict:
        cleaned = super().clean()
        blocks = _parse_json_list(cleaned.get("blocks_json") or "")
        gallery = _parse_json_list(cleaned.get("gallery_json") or "")
        cleaned["parsed_blocks"] = blocks
        cleaned["parsed_gallery"] = gallery
        body = (cleaned.get("body") or "").strip()
        has_block_content = any(
            (b.get("text") or "").strip() or (b.get("url") or "").strip() for b in blocks
        )
        if not body and not has_block_content:
            self.add_error("body", _("يرجى إضافة فقرة واحدة أو صورة واحدة على الأقل داخل محتوى الخبر."))
        return cleaned

    def sync_entities(self, obj: Article) -> None:
        """Persist M2M entities and keep primary single FKs synced to first selected item."""
        def _ids(key: str) -> list[int]:
            raw = (self.cleaned_data.get(key) or "").strip()
            return list(dict.fromkeys(int(x) for x in raw.split(",") if x.strip().isdigit()))

        l_ids, t_ids, p_ids, m_ids = _ids("leagues_ids"), _ids("teams_ids"), _ids("players_ids"), _ids("matches_ids")
        obj.leagues.set(l_ids)
        obj.teams.set(t_ids)
        obj.players.set(p_ids)
        obj.matches.set(m_ids)
        Article.objects.filter(pk=obj.pk).update(
            league_id=l_ids[0] if l_ids else None, team_id=t_ids[0] if t_ids else None,
            player_id=p_ids[0] if p_ids else None, match_id=m_ids[0] if m_ids else None,
        )

    def save(self, commit: bool = True) -> Article:
        obj = super().save(commit=False)
        blocks = self.cleaned_data.get("parsed_blocks")
        gallery = self.cleaned_data.get("parsed_gallery")
        if blocks is not None:
            obj.blocks = blocks
        if gallery is not None:
            obj.gallery = gallery
        if commit:
            obj.save()
            self.sync_entities(obj)
        return obj


class AdCampaignForm(forms.ModelForm):
    start_at = _dt_field(_("تاريخ البدء"))
    end_at = _dt_field(_("تاريخ الانتهاء"))
    devices_choices = forms.MultipleChoiceField(
        label=_("الأجهزة المستهدفة"),
        required=False,
        choices=[("desktop", "💻 ديسكتوب"), ("tablet", "📱 تابلت"), ("mobile", "📲 موبايل")],
        widget=forms.CheckboxSelectMultiple(),
        initial=["desktop", "tablet", "mobile"],
    )

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        for opt_field in ("in_article_paragraph", "priority", "weight", "pricing_model", "budget_usd", "dimensions"):
            self.fields[opt_field].required = False
        self.site_page_choices = get_site_page_choices()
        if not (self.instance and self.instance.pk):
            self.fields["ad_type"].initial = AdCampaign.AdTypeChoices.CUSTOM_HTML
            self.fields["target_pages"].initial = "all"
        if self.instance and self.instance.pk and self.instance.devices:
            self.fields["devices_choices"].initial = self.instance.devices

    class Meta:
        model = AdCampaign
        fields = [
            "name", "advertiser_name", "ad_type", "placement", "dimensions", "in_article_paragraph",
            "media_asset", "image_desktop", "image_mobile", "target_url", "cta_text", "html_code",
            "open_in_new_tab", "is_sponsored_rel",
            "target_pages", "target_countries", "target_league",
            "start_at", "end_at", "is_active", "priority", "ab_group", "weight",
            "pricing_model", "budget_usd", "max_impressions", "max_clicks",
        ]
        widgets = {
            "name": forms.TextInput(attrs={"class": "input", "placeholder": "مثال: بانر راعي قمة الجولة"}),
            "advertiser_name": forms.TextInput(attrs={"class": "input", "placeholder": "اسم الشركة أو المعلن"}),
            "ad_type": forms.Select(attrs={"class": "select"}),
            "placement": forms.Select(attrs={"class": "select", "id": "id_placement"}),
            "dimensions": forms.TextInput(attrs={"class": "input num", "id": "id_dimensions", "placeholder": "728x90"}),
            "in_article_paragraph": forms.NumberInput(attrs={"class": "input num", "min": 1, "max": 20}),
            "media_asset": forms.HiddenInput(attrs={"id": "id_media_asset"}),
            "image_desktop": forms.ClearableFileInput(attrs={"class": "ed-file-hidden", "accept": "image/*"}),
            "image_mobile": forms.ClearableFileInput(attrs={"class": "ed-file-hidden", "accept": "image/*"}),
            "target_url": forms.TextInput(attrs={"class": "input", "dir": "ltr", "placeholder": "https://..."}),
            "cta_text": forms.TextInput(attrs={"class": "input", "placeholder": "اشترك الآن"}),
            "html_code": forms.Textarea(attrs={"class": "input num", "dir": "ltr", "rows": 3, "placeholder": "<ins class='adsbygoogle' ...></ins>"}),
            "open_in_new_tab": forms.CheckboxInput(attrs={"class": "toggle-input"}),
            "is_sponsored_rel": forms.CheckboxInput(attrs={"class": "toggle-input"}),
            "target_pages": forms.TextInput(attrs={"class": "input", "placeholder": "all أو home,matches,news"}),
            "target_countries": forms.TextInput(attrs={"class": "input", "placeholder": "ALL أو SA,EG,JO,AE"}),
            "target_league": forms.HiddenInput(attrs={"id": "id_target_league"}),
            "is_active": forms.CheckboxInput(attrs={"class": "toggle-input"}),
            "priority": forms.NumberInput(attrs={"class": "input num", "min": 1, "max": 10}),
            "ab_group": forms.TextInput(attrs={"class": "input num", "placeholder": "A / B"}),
            "weight": forms.NumberInput(attrs={"class": "input num", "min": 1, "max": 100}),
            "pricing_model": forms.Select(attrs={"class": "select"}),
            "budget_usd": forms.NumberInput(attrs={"class": "input num", "step": "0.01"}),
            "max_impressions": forms.NumberInput(attrs={"class": "input num"}),
            "max_clicks": forms.NumberInput(attrs={"class": "input num"}),
        }

    def save(self, commit: bool = True) -> AdCampaign:
        obj = super().save(commit=False)
        obj.devices = list(self.cleaned_data.get("devices_choices") or ["desktop", "tablet", "mobile"])
        obj.target_pages = (obj.target_pages or "all").strip() or "all"
        obj.in_article_paragraph = obj.in_article_paragraph or 2
        obj.priority = obj.priority or 1
        obj.weight = obj.weight or 100
        obj.pricing_model = obj.pricing_model or AdCampaign.PricingChoices.FIXED
        if obj.budget_usd is None:
            obj.budget_usd = 0
        if commit:
            obj.save()
        return obj


class AdGlobalSettingsForm(forms.ModelForm):
    class Meta:
        model = AdGlobalSettings
        fields = ["global_enabled", "cookie_consent_enabled", "ads_txt_content"]
        widgets = {
            "global_enabled": forms.CheckboxInput(attrs={"class": "toggle-input"}),
            "cookie_consent_enabled": forms.CheckboxInput(attrs={"class": "toggle-input"}),
            "ads_txt_content": forms.Textarea(attrs={"class": "input num", "dir": "ltr", "rows": 4}),
        }


class MediaUploadForm(forms.ModelForm):
    class Meta:
        model = MediaAsset
        fields = ["title", "file", "folder", "alt_text", "copyright_text", "tags"]
        labels = {
            "title": _("عنوان الصورة"),
            "file": _("ملف الصورة"),
            "folder": _("المجلد"),
            "alt_text": _("الوصف البديل (Alt)"),
            "copyright_text": _("حقوق التصوير"),
            "tags": _("الوسوم"),
        }
        widgets = {
            "title": forms.TextInput(attrs={"class": "input", "placeholder": "مثال: لقطة من ديربي الرياض"}),
            "file": forms.ClearableFileInput(attrs={"class": "input"}),
            "folder": forms.Select(attrs={"class": "select"}),
            "alt_text": forms.TextInput(attrs={"class": "input"}),
            "copyright_text": forms.TextInput(attrs={"class": "input", "placeholder": "عدسة هزازي سبورت"}),
            "tags": forms.TextInput(attrs={"class": "input", "placeholder": "ديربي, ملعب"}),
        }
