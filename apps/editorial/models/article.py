"""Article & ArticleRevision models for News & Rich Editor with scheduling & homepage TTL."""

import math
import re

from django.db import models
from django.utils import timezone
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _

from apps.core.models import AuditedModel
from apps.editorial.models.media import MediaAsset
from apps.leagues.models import League
from apps.matches.models import Match
from apps.players.models import Player
from apps.teams.models import Team


class Article(AuditedModel):
    class StatusChoices(models.TextChoices):
        DRAFT = "draft", _("مسودة")
        SCHEDULED = "scheduled", _("مجدول")
        PUBLISHED = "published", _("منشور")
        ARCHIVED = "archived", _("مؤرشف")

    class CategoryChoices(models.TextChoices):
        BREAKING = "breaking", _("أخبار عاجلة")
        TRANSFERS = "transfers", _("انتقالات")
        TACTICS = "tactics", _("تحليلات فنية")
        MATCH_REPORT = "match_report", _("تغطية مباريات")
        STATEMENTS = "statements", _("تصريحات")
        SPECIAL = "special", _("تقارير خاصة")

    title = models.CharField(_("العنوان الرئيسي"), max_length=220, db_index=True)
    subtitle = models.CharField(_("العنوان الفرعي"), max_length=260, blank=True)
    slug = models.SlugField(_("الرابط المختصر"), max_length=240, unique=True, blank=True, allow_unicode=True)
    excerpt = models.TextField(_("المقدمة المختصرة"), blank=True)
    body = models.TextField(_("محتوى الخبر"), blank=True)
    blocks = models.JSONField(_("كتل المحتوى"), default=list, blank=True)
    gallery = models.JSONField(_("معرض الصور"), default=list, blank=True)

    category = models.CharField(
        _("التصنيف"), max_length=24, choices=CategoryChoices.choices, default=CategoryChoices.MATCH_REPORT, db_index=True
    )
    status = models.CharField(
        _("الحالة"), max_length=16, choices=StatusChoices.choices, default=StatusChoices.DRAFT, db_index=True
    )
    tags = models.CharField(_("الوسوم"), max_length=260, blank=True)

    # Publishing & homepage duration controls
    published_at = models.DateTimeField(_("موعد النشر"), null=True, blank=True, db_index=True)
    homepage_until = models.DateTimeField(_("ظهور في الرئيسية حتى"), null=True, blank=True, db_index=True)
    expires_at = models.DateTimeField(_("أرشفة تلقائية في"), null=True, blank=True)
    is_breaking = models.BooleanField(_("خبر عاجل"), default=False, db_index=True)
    breaking_until = models.DateTimeField(_("عاجل حتى"), null=True, blank=True)
    is_pinned = models.BooleanField(_("تثبيت في الرئيسية"), default=False, db_index=True)
    pin_order = models.PositiveSmallIntegerField(_("ترتيب التثبيت"), default=0)

    # Media
    cover_media = models.ForeignKey(
        MediaAsset, verbose_name=_("صورة من المكتبة"), on_delete=models.SET_NULL, null=True, blank=True, related_name="articles"
    )
    cover_image = models.ImageField(_("أو رفع صورة غلاف"), upload_to="editorial/news/%Y/%m/", null=True, blank=True)
    cover_image_url = models.URLField(_("رابط صورة غلاف خارجي"), max_length=500, blank=True)
    image_alt = models.CharField(_("وصف الصورة (Alt)"), max_length=220, blank=True)
    image_credit = models.CharField(_("حقوق التصوير"), max_length=140, blank=True)
    author_name = models.CharField(_("اسم الكاتب"), max_length=120, blank=True, default="هزازي سبورت")
    source_url = models.URLField(_("رابط المصدر الأصلي"), max_length=500, null=True, blank=True, unique=True, db_index=True)

    # Sports entity links (primary FK kept for backwards compatibility + multi-select M2M)
    league = models.ForeignKey(League, on_delete=models.SET_NULL, null=True, blank=True, related_name="articles")
    match = models.ForeignKey(Match, on_delete=models.SET_NULL, null=True, blank=True, related_name="articles")
    team = models.ForeignKey(Team, on_delete=models.SET_NULL, null=True, blank=True, related_name="articles")
    player = models.ForeignKey(Player, on_delete=models.SET_NULL, null=True, blank=True, related_name="articles")
    leagues = models.ManyToManyField(League, verbose_name=_("الدوريات المرتبطة"), blank=True, related_name="multi_articles")
    matches = models.ManyToManyField(Match, verbose_name=_("المباريات المرتبطة"), blank=True, related_name="multi_articles")
    teams = models.ManyToManyField(Team, verbose_name=_("الأندية المرتبطة"), blank=True, related_name="multi_articles")
    players = models.ManyToManyField(Player, verbose_name=_("اللاعبون المرتبطون"), blank=True, related_name="multi_articles")

    # SEO & Analytics
    focus_keyword = models.CharField(_("الكلمة المفتاحية"), max_length=120, blank=True)
    meta_title = models.CharField(_("عنوان SEO"), max_length=160, blank=True)
    meta_description = models.CharField(_("وصف SEO"), max_length=260, blank=True)
    views_count = models.PositiveIntegerField(_("المشاهدات"), default=0)
    reading_time_minutes = models.PositiveSmallIntegerField(_("وقت القراءة (دقائق)"), default=1)

    class Meta:
        ordering = ["-is_pinned", "pin_order", "-published_at", "-created_at"]
        verbose_name = _("Article")
        verbose_name_plural = _("Articles")

    def __str__(self) -> str:
        return self.title

    @property
    def cover_url(self) -> str:
        if self.cover_image:
            return self.cover_image.url
        if self.cover_media and self.cover_media.file:
            return self.cover_media.file.url
        return self.cover_image_url or ""

    @property
    def is_live_on_homepage(self) -> bool:
        now = timezone.now()
        if self.status != self.StatusChoices.PUBLISHED:
            return False
        if self.published_at and self.published_at > now:
            return False
        return not (self.homepage_until and self.homepage_until < now)

    def compile_body_from_blocks(self) -> str:
        """Compile clean plain/markdown text from structured blocks for search & reading time."""
        parts: list[str] = []
        for blk in self.blocks or []:
            if not isinstance(blk, dict):
                continue
            btype = blk.get("type", "paragraph")
            text = (blk.get("text") or "").strip()
            if btype == "heading" and text:
                parts.append(f"## {text}")
            elif btype == "quote" and text:
                parts.append(f"> {text}")
            elif btype == "image":
                cap = (blk.get("caption") or "").strip()
                url = (blk.get("url") or "").strip()
                if url:
                    parts.append(f"![{cap}]({url})")
            elif btype == "embed":
                url = (blk.get("url") or "").strip()
                if url:
                    parts.append(url)
            elif text:
                parts.append(text)
        return "\n\n".join(parts)

    def save(self, *args, **kwargs) -> None:
        if self.blocks:
            compiled = self.compile_body_from_blocks()
            if compiled:
                self.body = compiled
        words = len(re.findall(r"\w+", self.body or ""))
        self.reading_time_minutes = max(1, math.ceil(words / 180))
        if self.status == self.StatusChoices.PUBLISHED and not self.published_at:
            self.published_at = timezone.now()
        if not self.slug:
            base = slugify(self.title, allow_unicode=True)[:180] or "news"
            slug_cand, idx = base, 1
            while Article.objects.filter(slug=slug_cand).exclude(pk=self.pk).exists():
                idx += 1
                slug_cand = f"{base}-{idx}"
            self.slug = slug_cand
        super().save(*args, **kwargs)


class ArticleRevision(models.Model):
    article = models.ForeignKey(Article, on_delete=models.CASCADE, related_name="revisions")
    title = models.CharField(max_length=220)
    body = models.TextField()
    saved_by_name = models.CharField(max_length=120, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
