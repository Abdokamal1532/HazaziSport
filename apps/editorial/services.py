"""Business services for Editorial: WebP conversion, Article revisions, Bulk actions & Placement map."""

import contextlib
from io import BytesIO
from pathlib import Path

from django.core.cache import cache
from django.core.files.base import ContentFile
from django.db import transaction
from django.urls import URLPattern, URLResolver, get_resolver
from PIL import Image

from apps.editorial.models import AdCampaign, Article, ArticleRevision, MediaAsset

_SKIP_URL_TOKENS = (
    "admin", "api", "delete", "toggle", "bulk", "export", "preview", "upload",
    "create", "edit", "update", "sync", "login", "logout", "password", "i18n",
    "ads_txt", "media", "static", "ping", "action", "settings", "health", "redirect",
)
_AR_PAGE_LABELS: dict[str, str] = {
    "portal:home": "🌐 الرئيسية (موقع المستخدم)",
    "portal:matches": "⚽ مركز المباريات (موقع المستخدم)",
    "portal:match_detail": "🏟️ تفاصيل المباراة (موقع المستخدم)",
    "portal:competitions": "🏆 دليل البطولات الـ 7 (موقع المستخدم)",
    "portal:competitions_category": "🏆 قسم بطولات محدد (موقع المستخدم)",
    "portal:league_detail": "🏆 تفاصيل البطولة والترتيب (موقع المستخدم)",
    "portal:news_list": "📰 مركز الأخبار (موقع المستخدم)",
    "portal:article_detail": "📄 قراءة الخبر (موقع المستخدم)",
    "portal:team_detail": "🛡️ صفحة النادي (موقع المستخدم)",
    "portal:player_detail": "🏃 صفحة اللاعب (موقع المستخدم)",
    "portal:search": "🔍 البحث الشامل (موقع المستخدم)",
    "portal:favorites": "★ صفحة المفضلة (موقع المستخدم)",
    "core:dashboard": "⚙️ لوحة التحكم الرئيسية",
    "matches:list": "⚽ صفحة المباريات",
    "matches:detail": "🏟️ صفحة تفاصيل المباراة",
    "teams:list": "🛡️ صفحة الأندية",
    "teams:detail": "🛡️ صفحة تفاصيل النادي",
    "players:list": "🏃 صفحة اللاعبين",
    "players:detail": "🏃 صفحة تفاصيل اللاعب",
    "leagues:list": "🏆 الدوريات والترتيب",
    "leagues:cups": "🥇 الكؤوس والبطولات",
    "leagues:detail": "🏆 صفحة تفاصيل الدوري",
    "editorial:news_list": "📰 صفحة الأخبار",
    "editorial:ads_list": "📢 صفحة الإعلانات",
}


def get_site_page_choices() -> list[tuple[str, str]]:
    """Auto-discover ALL project pages from Django URLs + any custom saved pages."""
    choices: list[tuple[str, str]] = [("all", "🌐 كل الصفحات (تشمل أي صفحة جديدة تلقائياً)")]
    seen: set[str] = {"all"}

    def _walk(patterns, ns: str = "") -> None:
        for p in patterns:
            if isinstance(p, URLResolver):
                sub_ns = f"{ns}:{p.namespace}" if (ns and p.namespace) else (p.namespace or ns)
                if any(tok in (sub_ns or "").lower() for tok in ("admin", "accounts")):
                    continue
                _walk(p.url_patterns, sub_ns)
            elif isinstance(p, URLPattern) and p.name:
                full_name = f"{ns}:{p.name}" if ns else p.name
                low = full_name.lower()
                if any(tok in low for tok in _SKIP_URL_TOKENS) or full_name in seen:
                    continue
                seen.add(full_name)
                label = _AR_PAGE_LABELS.get(full_name) or f"📄 {full_name.replace(':', ' / ').replace('_', ' ').title()}"
                choices.append((full_name, label))

    with contextlib.suppress(Exception):
        _walk(get_resolver().url_patterns)

    # Also include any custom pages previously saved in AdCampaign
    with contextlib.suppress(Exception):
        for raw in AdCampaign.objects.exclude(target_pages="").values_list("target_pages", flat=True).distinct():
            for code in (c.strip() for c in raw.split(",") if c.strip()):
                if code not in seen:
                    seen.add(code)
                    choices.append((code, f"📄 {code}"))
    return choices

PLACEMENT_SPECS: list[dict[str, str]] = [
    {"code": "leaderboard", "label": "أعلى الصفحة (Leaderboard)", "dim": "728x90", "icon": "🔝", "zone": "top"},
    {"code": "in_article", "label": "داخل الخبر (In-Article)", "dim": "728x90", "icon": "📰", "zone": "main"},
    {"code": "sidebar", "label": "الشريط الجانبي (Sidebar)", "dim": "300x250", "icon": "📌", "zone": "side"},
    {"code": "between_matches", "label": "بين المباريات (Matches)", "dim": "728x90", "icon": "⚽", "zone": "main"},
    {"code": "below_article", "label": "أسفل الخبر (Below Article)", "dim": "728x90", "icon": "⬇️", "zone": "main"},
    {"code": "mobile_sticky", "label": "شريط الموبايل اللاصق", "dim": "320x50", "icon": "📱", "zone": "bottom"},
    {"code": "popup", "label": "نافذة منبثقة (Popup)", "dim": "600x400", "icon": "💬", "zone": "overlay"},
]


def convert_to_webp(uploaded_file, max_width: int = 1600, quality: int = 82) -> tuple[ContentFile, int, int, int]:
    """Convert any uploaded image to compressed WebP and return (ContentFile, width, height, kb)."""
    img = Image.open(uploaded_file)
    if img.mode not in ("RGB", "RGBA"):
        img = img.convert("RGBA" if "A" in img.getbands() else "RGB")
    if img.width > max_width:
        ratio = max_width / float(img.width)
        img = img.resize((max_width, int(img.height * ratio)), Image.Resampling.LANCZOS)
    buf = BytesIO()
    img.save(buf, format="WEBP", quality=quality, method=6)
    data = buf.getvalue()
    stem = Path(getattr(uploaded_file, "name", "image")).stem[:80] or "image"
    return ContentFile(data, name=f"{stem}.webp"), img.width, img.height, max(1, len(data) // 1024)


@transaction.atomic
def save_media_asset(asset: MediaAsset, uploaded_file, user=None, to_webp: bool = True) -> MediaAsset:
    """Save a MediaAsset with optional automatic WebP conversion and dimension/size metadata."""
    if uploaded_file:
        if to_webp:
            content, w, h, kb = convert_to_webp(uploaded_file)
            asset.file.save(content.name, content, save=False)
            asset.width, asset.height, asset.file_size_kb = w, h, kb
        else:
            asset.file_size_kb = max(1, getattr(uploaded_file, "size", 0) // 1024)
    if user and user.is_authenticated:
        if not asset.pk:
            asset.created_by = user
        asset.updated_by = user
    asset.save()
    return asset


@transaction.atomic
def save_article_with_revision(article: Article, user=None) -> Article:
    """Save an Article and record a lightweight revision snapshot."""
    if user and user.is_authenticated:
        if not article.pk:
            article.created_by = user
        article.updated_by = user
    article.save()
    ArticleRevision.objects.create(
        article=article,
        title=article.title,
        body=article.body,
        saved_by_name=(user.get_full_name() or user.username) if (user and user.is_authenticated) else "",
    )
    cache.delete_many(["portal:home_data_v1", "portal:shell_data_v1", "portal:top_news_v1"])
    return article


@transaction.atomic
def bulk_articles_action(ids: list[int], action: str) -> int:
    qs = Article.objects.filter(pk__in=ids)
    cache.delete_many(["portal:home_data_v1", "portal:shell_data_v1", "portal:top_news_v1"])
    if action == "publish":
        return qs.update(status=Article.StatusChoices.PUBLISHED)
    if action == "archive":
        return qs.update(status=Article.StatusChoices.ARCHIVED)
    if action == "pin":
        return qs.update(is_pinned=True)
    if action == "unpin":
        return qs.update(is_pinned=False)
    if action == "delete":
        count, _ = qs.delete()
        return count
    return 0


def toggle_ad_active(ad: AdCampaign, user=None) -> AdCampaign:
    ad.is_active = not ad.is_active
    if user and user.is_authenticated:
        ad.updated_by = user
    ad.save(update_fields=["is_active", "updated_by", "updated_at"])
    return ad
