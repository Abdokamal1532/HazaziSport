"""Zero-overhead first-party tracking & cached 301/302 redirect middleware for Hazazi Sport."""

from __future__ import annotations

import hashlib
import re
import uuid
from contextlib import suppress
from datetime import timedelta
from urllib.parse import unquote, urlparse

from django.core.cache import cache
from django.db.models import F
from django.http import HttpResponsePermanentRedirect, HttpResponseRedirect
from django.utils import timezone
from django.utils.deprecation import MiddlewareMixin

from apps.analytics.geo import country_display_name, enrich_ip_intel, recompute_fan_score
from apps.analytics.models import PageVisit, URLRedirect, VisitorSession
from apps.analytics.services.fan_service import record_fan_visit

_SKIP_PREFIXES = (
    "/static/", "/media/", "/favicon.ico", "/robots.txt", "/sitemap", "/ads.txt",
    "/dashboard/", "/django-admin/", "/admin/", "/api/", "/accounts/", "/i18n/", "/__debug__/",
)
_SKIP_EXTS = (".css", ".js", ".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".ico", ".woff", ".woff2", ".map", ".json", ".xml")

BOT_PATTERNS = re.compile(
    r"(bot|crawl|spider|slurp|mediapartners|facebookexternalhit|bingpreview|whatsapp|telegrambot|headlesschrome|lighthouse|pagespeed|gtmetrix|pingdom|uptimerobot|curl|wget|python-requests|httpx|scrapy|ahrefs|semrush|mj12bot|dotbot|yandex|baiduspider)",
    re.I,
)


def get_client_ip(request) -> str:
    for hdr in ("HTTP_CF_CONNECTING_IP", "HTTP_X_REAL_IP", "HTTP_X_FORWARDED_FOR", "REMOTE_ADDR"):
        val = (request.META.get(hdr) or "").strip()
        if val:
            return val.split(",")[0].strip()[:45]
    return "127.0.0.1"


def _parse_ua(ua: str) -> tuple[str, str, str]:
    if not ua:
        return VisitorSession.DeviceType.UNKNOWN, "", ""
    if BOT_PATTERNS.search(ua):
        return VisitorSession.DeviceType.BOT, "Bot", "Bot"
    low = ua.lower()
    if "ipad" in low or ("tablet" in low) or ("android" in low and "mobile" not in low):
        dev = VisitorSession.DeviceType.TABLET
    elif any(k in low for k in ("mobile", "iphone", "android", "blackberry", "opera mini")):
        dev = VisitorSession.DeviceType.MOBILE
    else:
        dev = VisitorSession.DeviceType.DESKTOP

    browser = "Chrome" if ("chrome" in low and "edg" not in low) else (
        "Edge" if "edg" in low else ("Safari" if "safari" in low else ("Firefox" if "firefox" in low else ("Opera" if "opr" in low else "Other")))
    )
    os_name = "Android" if "android" in low else (
        "iOS" if ("iphone" in low or "ipad" in low) else ("Windows" if "windows" in low else ("macOS" if "mac os" in low else ("Linux" if "linux" in low else "Other")))
    )
    return dev, browser, os_name


def _classify_path(path: str) -> tuple[str, str]:
    """Map Hazazi Sport portal URL to (PageType, content_slug)."""
    p = unquote(path or "/").strip()
    if p in ("", "/"):
        return PageVisit.PageType.HOME, ""
    segs = [s for s in p.strip("/").split("/") if s]
    head = segs[0].lower() if segs else ""
    slug = segs[1][:320] if len(segs) > 1 else ""
    mapping = {
        "matches": PageVisit.PageType.MATCHES,
        "match": PageVisit.PageType.MATCH_DETAIL,
        "competitions": PageVisit.PageType.COMPETITIONS,
        "league": PageVisit.PageType.LEAGUE_DETAIL,
        "team": PageVisit.PageType.TEAM_DETAIL,
        "player": PageVisit.PageType.PLAYER_DETAIL,
        "news": PageVisit.PageType.ARTICLE_DETAIL if slug else PageVisit.PageType.NEWS_LIST,
        "search": PageVisit.PageType.SEARCH,
        "favorites": PageVisit.PageType.FAVORITES,
        "about": PageVisit.PageType.STATIC,
        "privacy": PageVisit.PageType.STATIC,
        "terms": PageVisit.PageType.STATIC,
        "contact": PageVisit.PageType.STATIC,
    }
    return mapping.get(head, PageVisit.PageType.OTHER), slug


class URLRedirectMiddleware(MiddlewareMixin):
    """Fast cached 301/302 redirect middleware (zero DB queries on cache hit)."""

    CACHE_KEY = "analytics:active_redirects_v1"

    def process_request(self, request):
        path = request.path or "/"
        if path.startswith(_SKIP_PREFIXES):
            return None
        with suppress(Exception):
            rules = cache.get(self.CACHE_KEY)
            if rules is None:
                rules = {
                    r["old_path"]: (r["id"], r["new_path"], r["status_code"])
                    for r in URLRedirect.objects.filter(is_active=True).values("id", "old_path", "new_path", "status_code")
                }
                cache.set(self.CACHE_KEY, rules, 300)
            hit = rules.get(path) or rules.get(path.rstrip("/") or "/")
            if hit:
                rid, target, code = hit
                URLRedirect.objects.filter(pk=rid).update(hit_count=F("hit_count") + 1)
                return HttpResponsePermanentRedirect(target) if code == 301 else HttpResponseRedirect(target)
        return None


class SportsAnalyticsMiddleware(MiddlewareMixin):
    """Lightweight first-party visitor & clickstream tracker for Hazazi Sport public pages."""

    def process_response(self, request, response):
        path = request.path or "/"
        low = path.lower()
        if request.method != "GET" or low.startswith(_SKIP_PREFIXES) or low.endswith(_SKIP_EXTS):
            return response

        vid = (request.COOKIES.get("hz_vid") or "").strip()[:64]
        new_cookie = False
        if not vid:
            vid = uuid.uuid4().hex[:32]
            new_cookie = True

        with suppress(Exception):
            ip = get_client_ip(request)
            ua = (request.META.get("HTTP_USER_AGENT") or "")[:600]
            dev_type, browser, os_name = _parse_ua(ua)
            now = timezone.now()
            skey = getattr(getattr(request, "session", None), "session_key", None) or hashlib.sha256(f"{ip}|{ua[:160]}".encode()).hexdigest()[:48]

            # Edge Geo Headers (Vercel / Cloudflare)
            cc = (request.META.get("HTTP_X_VERCEL_IP_COUNTRY") or request.META.get("HTTP_CF_IPCOUNTRY") or "").strip().upper()[:10]
            city = unquote(request.META.get("HTTP_X_VERCEL_IP_CITY") or "")[:100]
            region = unquote(request.META.get("HTTP_X_VERCEL_IP_COUNTRY_REGION") or "")[:100]

            ref = (request.META.get("HTTP_REFERER") or "")[:800]
            ref_dom = (urlparse(ref).netloc or "").lower().removeprefix("www.")[:200] if ref else ""
            host = (request.get_host() or "").split(":")[0].lower().removeprefix("www.")
            if ref_dom == host:
                ref_dom = ""

            cutoff = now - timedelta(minutes=30)
            session = (
                VisitorSession.objects.filter(visitor_uuid=vid, last_seen__gte=cutoff).order_by("-last_seen").first()
                or VisitorSession.objects.filter(session_key=skey, last_seen__gte=cutoff).order_by("-last_seen").first()
            )
            page_type, slug = _classify_path(path)
            user_obj = request.user if getattr(request, "user", None) and request.user.is_authenticated else None

            if session is None:
                prior = VisitorSession.objects.filter(visitor_uuid=vid).exists() if not new_cookie else False
                ip_intel = enrich_ip_intel(ip) if dev_type != VisitorSession.DeviceType.BOT else None
                if not cc and ip_intel:
                    cc = ip_intel.country_code
                if not city and ip_intel:
                    city = ip_intel.city
                session = VisitorSession.objects.create(
                    session_key=skey,
                    visitor_uuid=vid,
                    ip_address=ip,
                    ip_intel=ip_intel,
                    user=user_obj,
                    user_agent=ua,
                    device_type=dev_type,
                    browser=browser,
                    os=os_name,
                    screen_language=(request.META.get("HTTP_ACCEPT_LANGUAGE") or "")[:24],
                    country_code=cc,
                    country_name=country_display_name(cc),
                    region=region,
                    city=city,
                    referrer=ref,
                    referrer_domain=ref_dom,
                    utm_source=(request.GET.get("utm_source") or "")[:160],
                    utm_medium=(request.GET.get("utm_medium") or "")[:160],
                    utm_campaign=(request.GET.get("utm_campaign") or "")[:160],
                    landing_page=unquote(path)[:500],
                    exit_page=unquote(path)[:500],
                    page_views_count=1,
                    is_new_visitor=not prior,
                    first_seen=now,
                    last_seen=now,
                )
            else:
                VisitorSession.objects.filter(pk=session.pk).update(
                    page_views_count=F("page_views_count") + 1,
                    exit_page=unquote(path)[:500],
                    last_seen=now,
                )
                session.page_views_count += 1
                session.last_seen = now

            PageVisit.objects.create(
                session=session,
                ip_address=ip,
                path=unquote(path)[:500],
                query_string=(request.META.get("QUERY_STRING") or "")[:600],
                page_type=page_type,
                content_slug=slug,
                status_code=getattr(response, "status_code", 200),
                referrer=ref,
                timestamp=now,
            )
            if dev_type != VisitorSession.DeviceType.BOT:
                recompute_fan_score(session)
                record_fan_visit(vid, session, page_type, slug, path, search_q=(request.GET.get("q") or ""))

        if new_cookie and hasattr(response, "set_cookie"):
            response.set_cookie("hz_vid", vid, max_age=365 * 86400, samesite="Lax", httponly=False)
        return response
