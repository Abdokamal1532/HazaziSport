"""Template tags for rendering active Adsterra / AdSense / Banner ads in public portal pages."""

from django import template
from django.core.cache import cache
from django.db.models import Q
from django.utils import timezone
from django.utils.html import format_html
from django.utils.safestring import mark_safe

from apps.editorial.models import AdCampaign, AdGlobalSettings

register = template.Library()


def _get_active_ads() -> list[AdCampaign]:
    cached = cache.get("portal:active_ads_v1")
    if cached is not None:
        return cached
    solo = AdGlobalSettings.get_solo()
    if not solo.global_enabled:
        cache.set("portal:active_ads_v1", [], 20)
        return []
    now = timezone.now()
    ads = list(
        AdCampaign.objects.filter(is_active=True)
        .filter(Q(start_at__isnull=True) | Q(start_at__lte=now))
        .filter(Q(end_at__isnull=True) | Q(end_at__gte=now))
        .select_related("media_asset")
        .order_by("priority", "-created_at")[:80]
    )
    cache.set("portal:active_ads_v1", ads, 20)
    return ads


def _matches_page(ad: AdCampaign, view_name: str, short_name: str) -> bool:
    pages = [p.strip().lower() for p in (ad.target_pages or "all").split(",") if p.strip()]
    if not pages or "all" in pages:
        return True
    candidates = {c.lower() for c in (view_name, short_name) if c}
    return bool(candidates.intersection(pages))


@register.simple_tag(takes_context=True)
def render_ad(context, placement: str, limit: int = 1) -> str:
    """Render up to `limit` active ads for a placement on the current public page."""
    view_name = context.get("portal_view_name", "")
    short_name = context.get("portal_page_short", "")
    matched = [
        ad
        for ad in _get_active_ads()
        if ad.placement == placement and ad.is_running_now and _matches_page(ad, view_name, short_name)
    ][:limit]
    if not matched:
        return ""

    blocks: list[str] = []
    for ad in matched:
        if ad.html_code:
            inner = mark_safe(ad.html_code)
        elif ad.banner_url:
            rel = "sponsored noopener" if ad.is_sponsored_rel else "noopener"
            target = "_blank" if ad.open_in_new_tab else "_self"
            inner = format_html(
                '<a href="{}" target="{}" rel="{}" class="portal-ad-banner">'
                '<img src="{}" alt="{}" loading="lazy"></a>',
                ad.target_url or "#",
                target,
                rel,
                ad.banner_url,
                ad.name,
            )
        else:
            continue
        blocks.append(
            format_html(
                '<div class="portal-ad-slot portal-ad-{}" data-ad-id="{}">'
                '<span class="portal-ad-badge">إعلان</span>'
                '<button type="button" class="portal-ad-close" data-close-ad title="إخفاء الإعلان" aria-label="إخفاء الإعلان">✕</button>'
                '{}</div>',
                placement,
                ad.pk,
                inner,
            )
        )
    return mark_safe("".join(blocks))
