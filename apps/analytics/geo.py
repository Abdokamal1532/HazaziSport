"""IP Intelligence, Country Flag helpers, Fan Engagement Scoring & Cross-Session Visitor Profile."""

from __future__ import annotations

import os
from contextlib import suppress
from datetime import timedelta
from typing import Any

import httpx
from django.db.models import Sum
from django.utils import timezone

from apps.analytics.countries import COUNTRY_NAMES_AR
from apps.analytics.models import IPIntelligence, PageVisit, VisitorSession

_HOSTING_HINTS = ("amazon", "aws", "google cloud", "microsoft", "azure", "digitalocean", "hetzner", "ovh", "linode", "vultr", "cloudflare", "vpn", "proxy", "datacenter")


def country_code_to_flag(code: str) -> str:
    c = (code or "").strip().upper()
    if len(c) != 2 or not c.isalpha():
        return "🌐"
    return chr(127397 + ord(c[0])) + chr(127397 + ord(c[1]))


def country_display_name(code: str, fallback: str = "") -> str:
    c = (code or "").strip().upper()
    return COUNTRY_NAMES_AR.get(c) or fallback or c or "غير معروف"


def enrich_ip_intel(ip: str) -> IPIntelligence | None:
    """Return cached 30-day IPIntelligence, enriching via IPINFO_TOKEN only when stale/missing."""
    if not ip or ip in ("127.0.0.1", "::1") or ip.startswith(("10.", "192.168.", "172.16.")):
        return None
    cutoff = timezone.now() - timedelta(days=30)
    existing = IPIntelligence.objects.filter(ip_address=ip).first()
    if existing and existing.updated_at >= cutoff:
        return existing

    token = os.environ.get("IPINFO_TOKEN", "").strip()
    if not token:
        return existing

    with suppress(Exception):
        resp = httpx.get(f"https://ipinfo.io/{ip}/json", params={"token": token}, timeout=2.5)
        if resp.status_code == 200:
            d = resp.json()
            org = str(d.get("org") or "")
            org_low = org.lower()
            is_vpn = any(h in org_low for h in _HOSTING_HINTS)
            net_type = IPIntelligence.NetworkType.HOSTING if is_vpn else IPIntelligence.NetworkType.RESIDENTIAL
            loc = str(d.get("loc") or "").split(",")
            lat = float(loc[0]) if len(loc) == 2 and loc[0] else None
            lon = float(loc[1]) if len(loc) == 2 and loc[1] else None
            cc = str(d.get("country") or "").upper()[:10]
            obj, _ = IPIntelligence.objects.update_or_create(
                ip_address=ip,
                defaults={
                    "country_code": cc,
                    "country_name": country_display_name(cc),
                    "region": str(d.get("region") or "")[:120],
                    "city": str(d.get("city") or "")[:120],
                    "timezone_name": str(d.get("timezone") or "")[:100],
                    "latitude": lat,
                    "longitude": lon,
                    "asn": org.split(" ")[0][:64] if org.startswith("AS") else "",
                    "org_name": org[:255],
                    "isp": org[:255],
                    "network_type": net_type,
                    "is_vpn_or_hosting": is_vpn,
                },
            )
            return obj
    return existing


def recompute_fan_score(session: VisitorSession) -> tuple[int, str]:
    """Compute Hazazi Sport Fan Engagement Score (0–100) and tier (vip/engaged/casual/bounce)."""
    score = 0
    reasons: list[str] = []

    pvs = session.page_views_count or 1
    if pvs >= 6:
        score += 35
        reasons.append(f"تصفح عميق ({pvs} صفحات)")
    elif pvs >= 3:
        score += 20
        reasons.append(f"تصفح متعدد ({pvs} صفحات)")
    elif pvs == 2:
        score += 10

    total_time = (
        PageVisit.objects.filter(session=session).aggregate(t=Sum("time_on_page_seconds"))["t"] or 0
    )
    stay = max(total_time, session.duration_seconds)
    if stay >= 180:
        score += 30
        reasons.append(f"بقاء طويل ({stay // 60}د)")
    elif stay >= 45:
        score += 15
        reasons.append(f"قراءة فعّالة ({stay}ث)")

    types = set(PageVisit.objects.filter(session=session).values_list("page_type", flat=True)[:20])
    if PageVisit.PageType.MATCH_DETAIL in types:
        score += 15
        reasons.append("تابع تفاصيل مباراة")
    if PageVisit.PageType.ARTICLE_DETAIL in types:
        score += 10
        reasons.append("قرأ خبراً رياضياً")
    if PageVisit.PageType.FAVORITES in types:
        score += 10
        reasons.append("استخدم المفضلة")
    if not session.is_new_visitor:
        score += 10
        reasons.append("زائر عائد")

    score = min(100, score)
    if score >= 65:
        tier = VisitorSession.FanTier.VIP
    elif score >= 35:
        tier = VisitorSession.FanTier.ENGAGED
    elif pvs <= 1 and stay < 15:
        tier = VisitorSession.FanTier.BOUNCE
    else:
        tier = VisitorSession.FanTier.CASUAL

    VisitorSession.objects.filter(pk=session.pk).update(fan_score=score, fan_tier=tier, fan_reasons=reasons)
    return score, tier


def get_visitor_profile_payload(session_id: int) -> dict[str, Any] | None:
    """Return full cross-session visitor profile & chronological clickstream for Side Drawer."""
    sess = VisitorSession.objects.select_related("ip_intel").filter(pk=session_id).first()
    if not sess:
        return None
    visits = list(sess.page_visits.all().order_by("timestamp")[:80])
    steps = [
        {
            "step": i + 1,
            "path": v.path,
            "page_type": v.get_page_type_display(),
            "type_code": v.page_type,
            "status_code": v.status_code,
            "time_seconds": v.time_on_page_seconds or 0,
            "timestamp": timezone.localtime(v.timestamp).strftime("%Y-%m-%d %H:%M:%S"),
        }
        for i, v in enumerate(visits)
    ]
    total_sessions = (
        VisitorSession.objects.filter(visitor_uuid=sess.visitor_uuid).count()
        if sess.visitor_uuid
        else VisitorSession.objects.filter(ip_address=sess.ip_address).count()
    )
    cc = (sess.ip_intel.country_code if sess.ip_intel else "") or sess.country_code
    return {
        "id": sess.pk,
        "ip_address": sess.ip_address,
        "flag": country_code_to_flag(cc),
        "country": country_display_name(cc, sess.country_name),
        "city": sess.city or (sess.ip_intel.city if sess.ip_intel else "") or "—",
        "isp": sess.ip_intel.org_name if sess.ip_intel else "—",
        "is_vpn": bool(sess.ip_intel and sess.ip_intel.is_vpn_or_hosting),
        "device_type": sess.get_device_type_display(),
        "browser": sess.browser or "—",
        "os": sess.os or "—",
        "referrer": sess.referrer_domain or "مباشر",
        "utm_source": sess.utm_source or "",
        "fan_score": sess.fan_score,
        "fan_tier": sess.fan_tier,
        "fan_tier_label": sess.get_fan_tier_display(),
        "fan_reasons": sess.fan_reasons or [],
        "total_sessions": total_sessions,
        "page_views": sess.page_views_count,
        "duration": sess.duration_formatted,
        "first_seen": timezone.localtime(sess.first_seen).strftime("%Y-%m-%d %H:%M"),
        "last_seen": timezone.localtime(sess.last_seen).strftime("%Y-%m-%d %H:%M"),
        "steps": steps,
    }
