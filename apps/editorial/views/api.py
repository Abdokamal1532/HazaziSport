"""Connect-Ready JSON API endpoints for News, Ads serving, Click tracking & /ads.txt."""

from django.db.models import F, Q
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views import View

from apps.editorial.models import AdCampaign, AdGlobalSettings, Article


class PublicAdsTxtView(View):
    """Serve live /ads.txt directly from AdGlobalSettings."""

    def get(self, request: HttpRequest) -> HttpResponse:
        solo = AdGlobalSettings.get_solo()
        return HttpResponse(solo.ads_txt_content or "", content_type="text/plain; charset=utf-8")


class EditorialNewsApiView(View):
    """Connect-Ready JSON feed of active published articles (supports breaking, pinned, league, team, match)."""

    def get(self, request: HttpRequest) -> JsonResponse:
        now = timezone.now()
        qs = (
            Article.objects.filter(status=Article.StatusChoices.PUBLISHED)
            .filter(Q(published_at__isnull=True) | Q(published_at__lte=now))
            .filter(Q(expires_at__isnull=True) | Q(expires_at__gte=now))
            .only(
                "id", "title", "subtitle", "slug", "excerpt", "body", "blocks", "gallery", "category",
                "published_at", "homepage_until", "is_breaking", "breaking_until",
                "is_pinned", "pin_order", "views_count", "reading_time_minutes",
                "cover_image", "cover_media_id", "league_id", "team_id", "match_id", "player_id",
            )
        )
        if request.GET.get("breaking") == "1":
            qs = qs.filter(is_breaking=True).filter(Q(breaking_until__isnull=True) | Q(breaking_until__gte=now))
        if request.GET.get("homepage") == "1":
            qs = qs.filter(Q(homepage_until__isnull=True) | Q(homepage_until__gte=now))
        for param, field in (("league", "league_id"), ("team", "team_id"), ("match", "match_id")):
            val = (request.GET.get(param) or "").strip()
            if val.isdigit():
                qs = qs.filter(**{field: int(val)})

        data = [
            {
                "id": a.pk,
                "title": a.title,
                "subtitle": a.subtitle,
                "slug": a.slug,
                "excerpt": a.excerpt,
                "category": a.category,
                "published_at": a.published_at.isoformat() if a.published_at else None,
                "is_breaking": a.is_breaking,
                "is_pinned": a.is_pinned,
                "views": a.views_count,
                "reading_minutes": a.reading_time_minutes,
                "cover_url": a.cover_url,
                "blocks": a.blocks or [],
                "gallery": a.gallery or [],
            }
            for a in qs[:40]
        ]
        return JsonResponse({"ok": True, "count": len(data), "articles": data})


class EditorialAdsApiView(View):
    """Connect-Ready Ads serving endpoint filtered by placement, device, country & league."""

    def get(self, request: HttpRequest) -> JsonResponse:
        solo = AdGlobalSettings.get_solo()
        if not solo.global_enabled:
            return JsonResponse({"ok": True, "global_enabled": False, "ads": []})

        now = timezone.now()
        qs = (
            AdCampaign.objects.filter(is_active=True)
            .filter(Q(start_at__isnull=True) | Q(start_at__lte=now))
            .filter(Q(end_at__isnull=True) | Q(end_at__gte=now))
        )
        placement = (request.GET.get("placement") or "").strip()
        device = (request.GET.get("device") or "").strip().lower()
        page = (request.GET.get("page") or "").strip().lower()
        country = (request.GET.get("country") or "").strip().upper()
        league_id = (request.GET.get("league") or "").strip()
        if placement:
            qs = qs.filter(placement=placement)
        if league_id.isdigit():
            qs = qs.filter(Q(target_league_id__isnull=True) | Q(target_league_id=int(league_id)))

        matched: list[dict] = []
        matched_ids: list[int] = []
        for ad in qs[:100]:
            if not ad.is_running_now:
                continue
            if device and ad.devices and device not in ad.devices:
                continue
            ad_pages = [p.strip().lower() for p in (ad.target_pages or "all").split(",") if p.strip()]
            if page and "all" not in ad_pages and page not in ad_pages:
                continue
            countries = [c.strip().upper() for c in (ad.target_countries or "ALL").split(",") if c.strip()]
            if country and "ALL" not in countries and country not in countries:
                continue
            matched_ids.append(ad.pk)
            matched.append({
                "id": ad.pk,
                "name": ad.name,
                "type": ad.ad_type,
                "placement": ad.placement,
                "dimensions": ad.dimensions,
                "target_pages": ad_pages or ["all"],
                "in_article_paragraph": ad.in_article_paragraph,
                "banner_url": ad.banner_url,
                "mobile_banner_url": ad.image_mobile.url if ad.image_mobile else ad.banner_url,
                "target_url": ad.target_url,
                "cta_text": ad.cta_text,
                "html_code": ad.html_code,
                "open_in_new_tab": ad.open_in_new_tab,
                "rel": "sponsored noopener" if ad.is_sponsored_rel else "noopener",
                "ab_group": ad.ab_group,
                "priority": ad.priority,
            })
        if matched_ids and request.GET.get("track") == "1":
            AdCampaign.objects.filter(pk__in=matched_ids).update(impressions=F("impressions") + 1)
        return JsonResponse({"ok": True, "global_enabled": True, "count": len(matched), "ads": matched})


class EditorialAdClickApiView(View):
    """Increment click counter for an ad campaign."""

    def post(self, request: HttpRequest, pk: int) -> JsonResponse:
        ad = get_object_or_404(AdCampaign, pk=pk)
        AdCampaign.objects.filter(pk=ad.pk).update(clicks=F("clicks") + 1)
        return JsonResponse({"ok": True, "target_url": ad.target_url})
