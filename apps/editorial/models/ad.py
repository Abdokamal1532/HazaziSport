"""AdCampaign & AdGlobalSettings models for Connect-Ready Ads Manager with Visual Placements."""

from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.models import AuditedModel
from apps.editorial.models.media import MediaAsset
from apps.leagues.models import League


class AdCampaign(AuditedModel):
    class AdTypeChoices(models.TextChoices):
        CUSTOM_BANNER = "custom_banner", _("بانر صورة مخصص")
        ADSENSE = "adsense", _("Google AdSense")
        GAM = "gam", _("Google Ad Manager")
        VIDEO = "video_youtube", _("فيديو / YouTube")
        AFFILIATE = "affiliate", _("أفلييت / روابط تسويقية")
        CUSTOM_HTML = "custom_html", _("كود HTML مخصص")
        NATIVE = "native_card", _("إعلان مدمج (Native)")

    class PlacementChoices(models.TextChoices):
        LEADERBOARD = "leaderboard", _("أعلى الصفحة (Leaderboard 728×90)")
        SIDEBAR = "sidebar", _("الشريط الجانبي (Sidebar 300×250)")
        IN_ARTICLE = "in_article", _("داخل الخبر (In-Article 728×90)")
        BELOW_ARTICLE = "below_article", _("أسفل الخبر (Below Article 728×90)")
        BETWEEN_MATCHES = "between_matches", _("بين المباريات (Between Matches 728×90)")
        MOBILE_STICKY = "mobile_sticky", _("شريط الموبايل اللاصق (320×50)")
        POPUP = "popup", _("نافذة منبثقة (Popup 600×400)")

    class PricingChoices(models.TextChoices):
        FIXED = "fixed", _("ثابت (Fixed)")
        CPM = "cpm", _("لكل 1000 ظهور (CPM)")
        CPC = "cpc", _("لكل نقرة (CPC)")

    name = models.CharField(_("اسم الحملة الإعلانية"), max_length=180, db_index=True)
    advertiser_name = models.CharField(_("اسم المعلن / الشركة"), max_length=140, blank=True)
    ad_type = models.CharField(
        _("نوع الإعلان"), max_length=24, choices=AdTypeChoices.choices, default=AdTypeChoices.CUSTOM_BANNER, db_index=True
    )
    placement = models.CharField(
        _("موضع الإعلان"), max_length=32, choices=PlacementChoices.choices, default=PlacementChoices.LEADERBOARD, db_index=True
    )
    dimensions = models.CharField(_("المقاس (بكسل)"), max_length=32, default="728x90", blank=True)
    in_article_paragraph = models.PositiveSmallIntegerField(_("بعد الفقرة رقم"), default=2)

    # Creative assets
    media_asset = models.ForeignKey(
        MediaAsset, verbose_name=_("صورة من المكتبة"), on_delete=models.SET_NULL, null=True, blank=True, related_name="ads"
    )
    image_desktop = models.ImageField(_("صورة الديسكتوب"), upload_to="editorial/ads/%Y/%m/", null=True, blank=True)
    image_mobile = models.ImageField(_("صورة الموبايل (اختياري)"), upload_to="editorial/ads/%Y/%m/", null=True, blank=True)
    target_url = models.CharField(_("رابط الوجهة (URL)"), max_length=400, blank=True)
    cta_text = models.CharField(_("نص الزر (CTA)"), max_length=80, blank=True)
    html_code = models.TextField(_("كود الإعلان (AdSense / HTML / Embed)"), blank=True)
    open_in_new_tab = models.BooleanField(_("فتح في تبويب جديد"), default=True)
    is_sponsored_rel = models.BooleanField(_("إضافة rel=sponsored"), default=True)

    # Targeting
    devices = models.JSONField(_("الأجهزة المستهدفة"), default=list, blank=True)
    target_pages = models.CharField(_("الصفحات المستهدفة"), max_length=160, default="all", blank=True)
    target_countries = models.CharField(_("الدول المستهدفة"), max_length=160, default="ALL", blank=True)
    target_league = models.ForeignKey(
        League, verbose_name=_("تخصيص لدوري معيّن"), on_delete=models.SET_NULL, null=True, blank=True, related_name="ads"
    )

    # Schedule, Priority & Budget
    start_at = models.DateTimeField(_("تاريخ البدء"), null=True, blank=True)
    end_at = models.DateTimeField(_("تاريخ الانتهاء"), null=True, blank=True)
    is_active = models.BooleanField(_("نشط"), default=True, db_index=True)
    priority = models.PositiveSmallIntegerField(_("الأولوية (1 الأعلى)"), default=1)
    ab_group = models.CharField(_("مجموعة A/B"), max_length=4, blank=True)
    weight = models.PositiveSmallIntegerField(_("نسبة الظهور (%)"), default=100)
    pricing_model = models.CharField(_("نموذج التسعير"), max_length=12, choices=PricingChoices.choices, default=PricingChoices.FIXED)
    budget_usd = models.DecimalField(_("الميزانية ($)"), max_digits=10, decimal_places=2, default=0)
    max_impressions = models.PositiveIntegerField(_("الحد الأقصى للظهور"), null=True, blank=True)
    max_clicks = models.PositiveIntegerField(_("الحد الأقصى للنقرات"), null=True, blank=True)

    # Live Analytics
    impressions = models.PositiveIntegerField(_("مرات الظهور"), default=0)
    clicks = models.PositiveIntegerField(_("النقرات"), default=0)
    revenue_usd = models.DecimalField(_("العائد التقديري ($)"), max_digits=10, decimal_places=2, default=0)

    class Meta:
        ordering = ["-is_active", "priority", "-created_at"]
        verbose_name = _("Ad Campaign")
        verbose_name_plural = _("Ad Campaigns")

    def __str__(self) -> str:
        return self.name

    @property
    def ctr(self) -> float:
        return round((self.clicks / self.impressions) * 100, 2) if self.impressions else 0.0

    @property
    def banner_url(self) -> str:
        if self.image_desktop:
            return self.image_desktop.url
        if self.media_asset and self.media_asset.file:
            return self.media_asset.file.url
        return ""

    @property
    def is_running_now(self) -> bool:
        now = timezone.now()
        if not self.is_active:
            return False
        if self.start_at and self.start_at > now:
            return False
        if self.end_at and self.end_at < now:
            return False
        if self.max_impressions and self.impressions >= self.max_impressions:
            return False
        return not (self.max_clicks and self.clicks >= self.max_clicks)


class AdGlobalSettings(models.Model):
    global_enabled = models.BooleanField(_("تفعيل الإعلانات على مستوى الموقع"), default=True)
    cookie_consent_enabled = models.BooleanField(_("تفعيل شريط موافقة الكوكيز"), default=True)
    ads_txt_content = models.TextField(
        _("محتوى ملف ads.txt"),
        blank=True,
        default="# Hazazi Sport Authorized Digital Sellers\n",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("Ad Global Settings")

    @classmethod
    def get_solo(cls) -> "AdGlobalSettings":
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj
