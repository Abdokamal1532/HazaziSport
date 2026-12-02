"""CSV Exports, Stay-Time Beacon & Weekly Cron endpoints for Hazazi Sport Analytics."""

from __future__ import annotations

import csv
import json
import os
from datetime import timedelta

from django.http import HttpRequest, HttpResponse, JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from apps.analytics.geo import recompute_fan_score
from apps.analytics.middleware import BOT_PATTERNS, get_client_ip
from apps.analytics.models import PageVisit, VisitorSession
from apps.analytics.selectors import get_overview_payload, parse_period
from apps.analytics.services.ai_analyst import send_weekly_executive_email
from apps.analytics.services.fan_service import add_fan_stay_time
from apps.analytics.services.ga4 import get_ga4_deep_dive
from apps.analytics.services.gsc import get_gsc_deep_dive
from apps.analytics.services.meta import get_meta_deep_dive


@require_GET
def analytics_export_csv(request: HttpRequest) -> HttpResponse:
    if not (request.user.is_authenticated and request.user.is_staff):
        return HttpResponse("Unauthorized", status=403)
    kind = request.GET.get("kind", "overview")
    period = request.GET.get("period", "30d")
    sd, ed = request.GET.get("start_date"), request.GET.get("end_date")
    _, s_dt, e_dt, _, _ = parse_period(period, sd, ed)
    s_d, e_d = timezone.localtime(s_dt).date(), timezone.localtime(e_dt).date()

    resp = HttpResponse(content_type="text/csv; charset=utf-8-sig")
    resp["Content-Disposition"] = f'attachment; filename="hazazi_{kind}_{s_d}_to_{e_d}.csv"'
    w = csv.writer(resp)

    if kind == "ga4":
        data = get_ga4_deep_dive(s_d, e_d)
        w.writerow(["Path", "Title", "Views", "Users", "Avg Engagement"])
        for p in data.get("top_pages", []):
            w.writerow([p["path"], p["title"], p["views"], p["users"], p["avg_engagement"]])
    elif kind == "gsc":
        data = get_gsc_deep_dive(s_d, e_d)
        w.writerow(["Keyword", "Clicks", "Impressions", "CTR (%)", "Position", "Tier"])
        for q in data.get("queries", []):
            w.writerow([q["query"], q["clicks"], q["impressions"], q["ctr"], q["position"], q["tier"]])
    elif kind == "meta":
        data = get_meta_deep_dive(s_d, e_d)
        w.writerow(["Date", "Message", "Reactions", "Comments", "Shares", "Engagement %", "URL"])
        for p in data.get("posts", []):
            w.writerow([p["created_time"], p["message"], p["reactions"], p["comments"], p["shares"], p["engagement_rate"], p["permalink_url"]])
    else:
        data = get_overview_payload(period=period, start_str=sd, end_str=ed)
        w.writerow(["IP", "Country", "City", "Device", "Channel", "Landing Page", "Pages", "Duration", "Fan Score", "Last Seen"])
        for s in data.get("recent_sessions", []):
            w.writerow([s["ip"], s["country"], s["city"], s["device"], s["channel"], s["landing_page"], s["pages"], s["duration"], s["fan_score"], s["last_seen"]])
    return resp


@csrf_exempt
@require_POST
def track_page_time_beacon(request: HttpRequest) -> JsonResponse:
    """Lightweight navigator.sendBeacon stay-time tracker (/api/analytics/track-time/)."""
    ua = request.META.get("HTTP_USER_AGENT", "")
    if ua and BOT_PATTERNS.search(ua):
        return JsonResponse({"status": "ignored"})
    try:
        body = json.loads(request.body.decode("utf-8") or "{}")
        sec = min(14400, int(body.get("duration_seconds", 0)))
    except Exception:
        return JsonResponse({"status": "invalid"}, status=400)
    if sec <= 0:
        return JsonResponse({"status": "ignored"})

    vid = (request.COOKIES.get("hz_vid") or "").strip()[:64]
    ip = get_client_ip(request)
    cutoff = timezone.now() - timedelta(hours=12)
    sess = (
        (VisitorSession.objects.filter(visitor_uuid=vid, last_seen__gte=cutoff).order_by("-last_seen").first() if vid else None)
        or VisitorSession.objects.filter(ip_address=ip, last_seen__gte=cutoff).order_by("-last_seen").first()
    )
    if not sess:
        return JsonResponse({"status": "no_session"})
    path = str(body.get("path") or "")[:500]
    visit = (
        PageVisit.objects.filter(session=sess, path=path, timestamp__gte=cutoff).order_by("-timestamp").first()
        or PageVisit.objects.filter(session=sess, timestamp__gte=cutoff).order_by("-timestamp").first()
    )
    if visit:
        visit.time_on_page_seconds = (visit.time_on_page_seconds or 0) + sec
        visit.save(update_fields=["time_on_page_seconds"])
        recompute_fan_score(sess)
        add_fan_stay_time(vid or sess.visitor_uuid, path, sec)
        return JsonResponse({"status": "ok", "seconds": visit.time_on_page_seconds})
    return JsonResponse({"status": "no_visit"})


@csrf_exempt
@require_GET
def analytics_weekly_cron(request: HttpRequest) -> JsonResponse:
    """Protected Vercel Cron endpoint sending weekly HTML executive summary."""
    expected = os.environ.get("CRON_SECRET", "").strip()
    hdr = (request.META.get("HTTP_AUTHORIZATION") or "").replace("Bearer ", "").strip()
    provided = hdr or (request.GET.get("secret") or "").strip()
    if not expected or provided != expected:
        return JsonResponse({"error": "Forbidden"}, status=403)
    try:
        res = send_weekly_executive_email(get_overview_payload(period="7d"))
        return JsonResponse(res, status=200 if res.get("sent") else 500)
    except Exception as exc:
        return JsonResponse({"sent": False, "error": str(exc)}, status=500)
