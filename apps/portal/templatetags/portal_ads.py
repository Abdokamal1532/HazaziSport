"""Template tags for rendering active Adsterra / AdSense / Banner ads safely in sandboxed iframes."""

import re

from django import template
from django.core.cache import cache
from django.db.models import Q
from django.utils import timezone
from django.utils.html import format_html
from django.utils.safestring import mark_safe

from apps.editorial.models import AdCampaign, AdGlobalSettings

register = template.Library()

_DEFAULT_DIMS: dict[str, tuple[int, int]] = {
    "leaderboard": (728, 90),
    "between_matches": (728, 90),
    "in_article": (728, 90),
    "below_article": (728, 90),
    "sidebar": (300, 250),
    "mobile_sticky": (320, 50),
    "popup": (300, 250),
}


def _get_active_ads() -> list[AdCampaign]:
    cached = cache.get("portal:active_ads_v2")
    if cached is not None:
        return cached
    solo = AdGlobalSettings.get_solo()
    if not solo.global_enabled:
        cache.set("portal:active_ads_v2", [], 20)
        return []
    now = timezone.now()
    ads = list(
        AdCampaign.objects.filter(is_active=True)
        .filter(Q(start_at__isnull=True) | Q(start_at__lte=now))
        .filter(Q(end_at__isnull=True) | Q(end_at__gte=now))
        .select_related("media_asset")
        .order_by("priority", "-created_at")[:80]
    )
    cache.set("portal:active_ads_v2", ads, 20)
    return ads


def _matches_page(ad: AdCampaign, view_name: str, short_name: str) -> bool:
    pages = [p.strip().lower() for p in (ad.target_pages or "all").split(",") if p.strip()]
    if not pages or "all" in pages:
        return True
    candidates = {c.lower() for c in (view_name, short_name) if c}
    return bool(candidates.intersection(pages))


def _parse_dims(ad: AdCampaign) -> tuple[int, int]:
    """Extract (width, height) from ad.dimensions or html_code atOptions, falling back to placement defaults."""
    m = re.search(r"(\d{2,4})\s*[xX×]\s*(\d{2,4})", ad.dimensions or "")
    if m:
        return int(m.group(1)), int(m.group(2))
    wm = re.search(r"['\"]width['\"]\s*:\s*(\d{2,4})", ad.html_code or "")
    hm = re.search(r"['\"]height['\"]\s*:\s*(\d{2,4})", ad.html_code or "")
    if wm and hm:
        return int(wm.group(1)), int(hm.group(1))
    return _DEFAULT_DIMS.get(ad.placement, (728, 90))


def _render_sandboxed_html_ad(ad: AdCampaign) -> str:
    """Isolate third-party JS ads in a strict sandboxed iframe that BLOCKS top-level mobile redirects."""
    w, h = _parse_dims(ad)
    srcdoc = (
        "<!doctype html><html><head><meta charset='utf-8'></head>"
        "<body style='margin:0;padding:0;display:flex;justify-content:center;align-items:center;"
        "overflow:hidden;background:transparent'>"
        f"{ad.html_code}"
        "</body></html>"
    )
    return format_html(
        '<iframe class="portal-ad-frame" title="{}" srcdoc="{}" '
        'sandbox="allow-scripts allow-popups allow-popups-to-escape-sandbox" '
        'scrolling="no" frameborder="0" loading="lazy" '
        'style="border:0;width:{}px;max-width:100%;height:{}px;display:block;margin:0 auto;overflow:hidden"></iframe>',
        ad.name,
        srcdoc,
        w,
        h,
    )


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
            inner = _render_sandboxed_html_ad(ad)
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
