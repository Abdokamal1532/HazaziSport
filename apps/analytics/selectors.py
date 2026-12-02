"""Read-only analytics selectors: First-Party Overview, Hourly Peaks, Browsers/OS, Top Pages & 404s."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, time, timedelta
from typing import Any

from django.core.cache import cache
from django.db.models import Avg, Count, Q
from django.db.models.functions import ExtractHour, TruncDate
from django.utils import timezone

from apps.analytics.geo import country_code_to_flag, country_display_name
from apps.analytics.models import PageVisit, URLRedirect, VisitorSession
from apps.analytics.services.google_auth import calc_growth, format_duration


def parse_period(period: str = "7d", start_str: str | None = None, end_str: str | None = None):
    now = timezone.localtime(timezone.now())
    today = now.date()
    if start_str and end_str:
        try:
            sd = datetime.strptime(start_str, "%Y-%m-%d").date()
            ed = datetime.strptime(end_str, "%Y-%m-%d").date()
            if sd <= ed:
                span = max(1, (ed - sd).days + 1)
                start_dt = timezone.make_aware(datetime.combine(sd, time.min))
                end_dt = timezone.make_aware(datetime.combine(ed, time.max))
                prev_end = start_dt - timedelta(seconds=1)
                prev_start = prev_end - timedelta(days=span)
                return "custom", start_dt, end_dt, prev_start, prev_end
        except ValueError:
            pass

    days_map = {"today": 1, "7d": 7, "30d": 30, "90d": 90}
    days = days_map.get(period, 7)
    sd = today if days == 1 else (today - timedelta(days=days - 1))
    start_dt = timezone.make_aware(datetime.combine(sd, time.min))
    end_dt = now
    prev_end = start_dt - timedelta(seconds=1)
    prev_start = prev_end - timedelta(days=days)
    return (period if period in days_map else "7d"), start_dt, end_dt, prev_start, prev_end


def _classify_channel(ref_domain: str, utm_source: str, utm_medium: str) -> str:
    src = f"{ref_domain} {utm_source} {utm_medium}".lower()
    if any(k in src for k in ("google", "bing", "yahoo", "duckduckgo", "yandex")):
        return "بحث عضوي (SEO)"
    if any(k in src for k in ("facebook", "fb.", "instagram", "t.co", "twitter", "x.com", "tiktok", "youtube", "telegram", "whatsapp")):
        return "سوشيال ميديا"
    if utm_medium.lower() in ("cpc", "ppc", "paid", "ads"):
        return "إعلانات مدفوعة"
    if ref_domain:
        return "إحالات خارجية"
    return "زيارات مباشرة"


def get_error_pages_breakdown(start_dt: datetime, end_dt: datetime) -> list[dict[str, Any]]:
    rows = list(
        PageVisit.objects.filter(timestamp__range=(start_dt, end_dt), status_code__gte=400)
        .values("path", "status_code")
        .annotate(hits=Count("id"))
        .order_by("-hits")[:25]
    )
    active_redirs = set(URLRedirect.objects.filter(is_active=True).values_list("old_path", flat=True))
    for r in rows:
        r["has_redirect"] = r["path"] in active_redirs
    return rows


def get_overview_payload(
    period: str = "7d",
    start_str: str | None = None,
    end_str: str | None = None,
    force_refresh: bool = False,
) -> dict[str, Any]:
    """Cached comprehensive first-party overview with hourly peaks, browsers, OS, top pages & geo."""
    cache_key = f"hz:analytics:ov_v2:{period}:{start_str or ''}:{end_str or ''}"
    if not force_refresh and (cached := cache.get(cache_key)) is not None:
        return cached

    p_key, start_dt, end_dt, prev_start, prev_end = parse_period(period, start_str, end_str)
    human_q = ~Q(device_type=VisitorSession.DeviceType.BOT)

    cur_qs = VisitorSession.objects.filter(human_q, last_seen__range=(start_dt, end_dt))
    prv_qs = VisitorSession.objects.filter(human_q, last_seen__range=(prev_start, prev_end))

    cur_visits, prv_visits = cur_qs.count(), prv_qs.count()
    unique_ips = cur_qs.values("ip_address").distinct().count()
    prv_ips = prv_qs.values("ip_address").distinct().count()

    pv_qs = PageVisit.objects.filter(timestamp__range=(start_dt, end_dt)).exclude(session__device_type=VisitorSession.DeviceType.BOT)
    prv_pv = PageVisit.objects.filter(timestamp__range=(prev_start, prev_end)).exclude(session__device_type=VisitorSession.DeviceType.BOT).count()
    cur_pv = pv_qs.count()

    avg_sec = pv_qs.filter(time_on_page_seconds__gt=0).aggregate(a=Avg("time_on_page_seconds"))["a"] or 0
    bounce_cnt = cur_qs.filter(page_views_count__lte=1).count()
    bounce_rate = round((bounce_cnt / cur_visits) * 100, 1) if cur_visits else 0.0
    pages_per_sess = round(cur_pv / cur_visits, 2) if cur_visits else 0.0
    active_now = VisitorSession.objects.filter(human_q, last_seen__gte=timezone.now() - timedelta(minutes=15)).count()
    bots_cnt = VisitorSession.objects.filter(device_type=VisitorSession.DeviceType.BOT, last_seen__range=(start_dt, end_dt)).count()

    # Daily trend (current + previous period counts aligned by index)
    daily_sess = {str(r["d"]): r["c"] for r in cur_qs.annotate(d=TruncDate("last_seen")).values("d").annotate(c=Count("id")) if r["d"]}
    daily_pv = {str(r["d"]): r["c"] for r in pv_qs.annotate(d=TruncDate("timestamp")).values("d").annotate(c=Count("id")) if r["d"]}
    prv_daily_map = {str(r["d"]): r["c"] for r in prv_qs.annotate(d=TruncDate("last_seen")).values("d").annotate(c=Count("id")) if r["d"]}
    prv_vals = [prv_daily_map[d] for d in sorted(prv_daily_map)]
    cur_dates = sorted(set(daily_sess) | set(daily_pv))
    daily = [
        {
            "date": d,
            "sessions": daily_sess.get(d, 0),
            "pageviews": daily_pv.get(d, 0),
            "prev_sessions": prv_vals[i] if i < len(prv_vals) else 0,
        }
        for i, d in enumerate(cur_dates)
    ]

    # 24-Hour Traffic Peaks
    hr_map = {
        int(r["h"]): r["c"]
        for r in pv_qs.annotate(h=ExtractHour("timestamp")).values("h").annotate(c=Count("id"))
        if r["h"] is not None
    }
    hourly = [{"hour": f"{h:02d}:00", "views": hr_map.get(h, 0)} for h in range(24)]

    # Channels
    ch_counts: dict[str, int] = defaultdict(int)
    for ref_d, us, um in cur_qs.values_list("referrer_domain", "utm_source", "utm_medium")[:2500]:
        ch_counts[_classify_channel(ref_d or "", us or "", um or "")] += 1
    channels = sorted([{"channel": k, "count": v} for k, v in ch_counts.items()], key=lambda x: x["count"], reverse=True)

    # Countries (up to 40 for World Map + table)
    countries = [
        {
            "code": (r["country_code"] or "XX").upper(),
            "flag": country_code_to_flag(r["country_code"] or ""),
            "name": country_display_name(r["country_code"] or "", r["country_name"] or ""),
            "count": r["c"],
            "pct": round((r["c"] / cur_visits) * 100, 1) if cur_visits else 0.0,
        }
        for r in cur_qs.values("country_code", "country_name").annotate(c=Count("id")).order_by("-c")[:40]
    ]

    devices = [{"device": r["device_type"], "count": r["c"]} for r in cur_qs.values("device_type").annotate(c=Count("id")).order_by("-c")]
    browsers = [{"name": r["browser"] or "أخرى", "count": r["c"]} for r in cur_qs.values("browser").annotate(c=Count("id")).order_by("-c")[:8]]
    os_list = [{"name": r["os"] or "أخرى", "count": r["c"]} for r in cur_qs.values("os").annotate(c=Count("id")).order_by("-c")[:8]]
    new_cnt = cur_qs.filter(is_new_visitor=True).count()
    fan_tiers = {r["fan_tier"]: r["c"] for r in cur_qs.values("fan_tier").annotate(c=Count("id"))}

    # Top 15 Visited Pages
    type_labels = dict(PageVisit.PageType.choices)
    top_pages = [
        {
            "path": r["path"],
            "page_type": type_labels.get(r["page_type"], r["page_type"]),
            "views": r["views"],
            "avg_time": format_duration(r["avg_t"] or 0),
        }
        for r in pv_qs.filter(status_code__lt=400)
        .values("path", "page_type")
        .annotate(views=Count("id"), avg_t=Avg("time_on_page_seconds"))
        .order_by("-views")[:15]
    ]

    recent = [
        {
            "id": s.pk, "ip": s.ip_address, "flag": country_code_to_flag(s.country_code),
            "country": country_display_name(s.country_code, s.country_name), "city": s.city or "—",
            "device": s.get_device_type_display(), "browser": s.browser or "—", "os": s.os or "—",
            "channel": _classify_channel(s.referrer_domain, s.utm_source, s.utm_medium),
            "landing_page": s.landing_page or "/", "pages": s.page_views_count, "duration": s.duration_formatted,
            "fan_score": s.fan_score, "fan_tier": s.fan_tier, "fan_tier_label": s.get_fan_tier_display(),
            "is_active": s.is_active, "last_seen": timezone.localtime(s.last_seen).strftime("%m-%d %H:%M"),
        }
        for s in cur_qs.order_by("-last_seen")[:25]
    ]

    data = {
        "period": p_key,
        "start_date": str(timezone.localtime(start_dt).date()),
        "end_date": str(timezone.localtime(end_dt).date()),
        "kpis": {
            "visits": cur_visits, "visits_growth": calc_growth(cur_visits, prv_visits),
            "unique_visitors": unique_ips, "unique_growth": calc_growth(unique_ips, prv_ips),
            "pageviews": cur_pv, "pageviews_growth": calc_growth(cur_pv, prv_pv),
            "avg_stay": format_duration(avg_sec), "avg_stay_sec": int(avg_sec),
            "bounce_rate": bounce_rate, "pages_per_session": pages_per_sess,
            "active_now": active_now, "bots_filtered": bots_cnt,
            "new_visitors": new_cnt, "returning_visitors": max(0, cur_visits - new_cnt),
        },
        "daily": daily, "hourly": hourly, "channels": channels, "countries": countries,
        "devices": devices, "browsers": browsers, "os_list": os_list, "fan_tiers": fan_tiers,
        "top_pages": top_pages, "error_pages": get_error_pages_breakdown(start_dt, end_dt)[:10],
        "recent_sessions": recent,
    }
    cache.set(cache_key, data, 45)
    return data
