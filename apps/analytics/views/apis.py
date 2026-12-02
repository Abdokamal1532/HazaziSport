"""JSON APIs for Hazazi Sport Pro Analytics Command Center."""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from django.http import HttpRequest, JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from apps.analytics.geo import get_visitor_profile_payload
from apps.analytics.models import VisitorSession
from apps.analytics.selectors import (
    get_error_pages_breakdown,
    get_overview_payload,
    parse_period,
)
from apps.analytics.services.ai_analyst import (
    get_ai_executive_analysis,
    send_report_to_telegram,
)
from apps.analytics.services.ga4 import get_ga4_deep_dive, get_ga4_realtime
from apps.analytics.services.gsc import get_gsc_deep_dive
from apps.analytics.services.health import get_clarity_insights, get_pagespeed_insights
from apps.analytics.services.meta import get_meta_deep_dive
from apps.analytics.sports_selectors import get_sports_intelligence_payload
from apps.analytics.views.exports import (
    analytics_export_csv,
    analytics_weekly_cron,
    track_page_time_beacon,
)

__all__ = [
    "analytics_ai_insights_api",
    "analytics_ai_telegram_api",
    "analytics_clarity_api",
    "analytics_export_csv",
    "analytics_ga4_api",
    "analytics_ga4_realtime_api",
    "analytics_gsc_api",
    "analytics_meta_api",
    "analytics_overview_api",
    "analytics_pagespeed_api",
    "analytics_profile_api",
    "analytics_pulse_api",
    "analytics_sports_api",
    "analytics_weekly_cron",
    "track_page_time_beacon",
]


def _staff_guard(request: HttpRequest) -> JsonResponse | None:
    if not (request.user.is_authenticated and request.user.is_staff):
        return JsonResponse({"error": "Unauthorized"}, status=403)
    return None


@require_GET
def analytics_overview_api(request: HttpRequest) -> JsonResponse:
    if err := _staff_guard(request):
        return err
    return JsonResponse(
        get_overview_payload(
            period=request.GET.get("period", "7d"),
            start_str=request.GET.get("start_date"),
            end_str=request.GET.get("end_date"),
            force_refresh=request.GET.get("refresh") == "1",
        )
    )


@require_GET
def analytics_pulse_api(request: HttpRequest) -> JsonResponse:
    """Unified 5-platform live snapshot executed IN PARALLEL (~1.5s total instead of 20s+)."""
    if err := _staff_guard(request):
        return err
    refresh = request.GET.get("refresh") == "1"
    p, s_dt, e_dt, _, _ = parse_period(request.GET.get("period", "30d"), request.GET.get("start_date"), request.GET.get("end_date"))
    s_d, e_d = timezone.localtime(s_dt).date(), timezone.localtime(e_dt).date()

    with ThreadPoolExecutor(max_workers=5) as pool:
        f_rt = pool.submit(get_ga4_realtime, refresh)
        f_ga4 = pool.submit(get_ga4_deep_dive, s_d, e_d, refresh)
        f_gsc = pool.submit(get_gsc_deep_dive, s_d, e_d, refresh)
        f_meta = pool.submit(get_meta_deep_dive, s_d, e_d, refresh)
        f_clr = pool.submit(get_clarity_insights, refresh)
        ga4_rt, ga4, gsc, meta, clarity = f_rt.result(), f_ga4.result(), f_gsc.result(), f_meta.result(), f_clr.result()

    active_1p = VisitorSession.objects.exclude(device_type=VisitorSession.DeviceType.BOT).filter(
        last_seen__gte=timezone.now() - timedelta(minutes=15)
    ).count()
    return JsonResponse({
        "period": p,
        "active_1p": active_1p,
        "ga4_rt": ga4_rt,
        "ga4": {"connected": ga4["connected"], "kpis": ga4["kpis"], "countries": ga4.get("countries", []), "error": ga4["error"]},
        "gsc": {"connected": gsc["connected"], "kpis": gsc["kpis"], "error": gsc["error"]},
        "meta": {"connected": meta["connected"], "kpis": meta["kpis"], "error": meta["error"]},
        "clarity": {"connected": clarity["connected"], "metrics": clarity["metrics"], "error": clarity["error"]},
    })


@require_GET
def analytics_sports_api(request: HttpRequest) -> JsonResponse:
    if err := _staff_guard(request):
        return err
    return JsonResponse(
        get_sports_intelligence_payload(
            period=request.GET.get("period", "30d"),
            start_str=request.GET.get("start_date"),
            end_str=request.GET.get("end_date"),
        )
    )


@require_GET
def analytics_profile_api(request: HttpRequest, pk: int) -> JsonResponse:
    if err := _staff_guard(request):
        return err
    data = get_visitor_profile_payload(pk)
    return JsonResponse(data) if data else JsonResponse({"error": "Not found"}, status=404)


@require_GET
def analytics_ga4_api(request: HttpRequest) -> JsonResponse:
    if err := _staff_guard(request):
        return err
    p, s_dt, e_dt, _, _ = parse_period(request.GET.get("period", "30d"), request.GET.get("start_date"), request.GET.get("end_date"))
    data = get_ga4_deep_dive(timezone.localtime(s_dt).date(), timezone.localtime(e_dt).date(), force_refresh=request.GET.get("refresh") == "1")
    data["period"] = p
    return JsonResponse(data)


@require_GET
def analytics_ga4_realtime_api(request: HttpRequest) -> JsonResponse:
    if err := _staff_guard(request):
        return err
    return JsonResponse(get_ga4_realtime(force_refresh=request.GET.get("refresh") == "1"))


@require_GET
def analytics_gsc_api(request: HttpRequest) -> JsonResponse:
    if err := _staff_guard(request):
        return err
    p, s_dt, e_dt, _, _ = parse_period(request.GET.get("period", "90d"), request.GET.get("start_date"), request.GET.get("end_date"))
    data = get_gsc_deep_dive(timezone.localtime(s_dt).date(), timezone.localtime(e_dt).date(), force_refresh=request.GET.get("refresh") == "1")
    data["period"] = p
    data["error_pages"] = get_error_pages_breakdown(s_dt, e_dt)
    return JsonResponse(data)


@require_GET
def analytics_meta_api(request: HttpRequest) -> JsonResponse:
    if err := _staff_guard(request):
        return err
    p, s_dt, e_dt, _, _ = parse_period(request.GET.get("period", "30d"), request.GET.get("start_date"), request.GET.get("end_date"))
    data = get_meta_deep_dive(timezone.localtime(s_dt).date(), timezone.localtime(e_dt).date(), force_refresh=request.GET.get("refresh") == "1")
    data["period"] = p
    return JsonResponse(data)


@require_GET
def analytics_pagespeed_api(request: HttpRequest) -> JsonResponse:
    if err := _staff_guard(request):
        return err
    url = (request.GET.get("url") or "https://hazazisport-ui-ux-nine.vercel.app/").strip()
    return JsonResponse(get_pagespeed_insights(url, force_refresh=request.GET.get("refresh") == "1"))


@require_GET
def analytics_clarity_api(request: HttpRequest) -> JsonResponse:
    if err := _staff_guard(request):
        return err
    return JsonResponse(get_clarity_insights(force_refresh=request.GET.get("refresh") == "1"))


@require_GET
def analytics_ai_insights_api(request: HttpRequest) -> JsonResponse:
    if err := _staff_guard(request):
        return err
    period = request.GET.get("period", "30d")
    sd, ed = request.GET.get("start_date"), request.GET.get("end_date")
    ov = get_overview_payload(period=period, start_str=sd, end_str=ed)
    sp = get_sports_intelligence_payload(period=period, start_str=sd, end_str=ed)
    combined = {
        "start_date": ov["start_date"], "end_date": ov["end_date"],
        "kpis": ov["kpis"], "channels": ov["channels"][:6], "countries": ov["countries"][:6],
        "top_matches": sp["top_matches"][:5], "top_articles": sp["top_articles"][:5], "catalog": sp["catalog"],
    }
    return JsonResponse(
        get_ai_executive_analysis(combined, lang=request.GET.get("lang", "ar"), force_refresh=request.GET.get("refresh") == "1")
    )


@csrf_exempt
@require_POST
def analytics_ai_telegram_api(request: HttpRequest) -> JsonResponse:
    if err := _staff_guard(request):
        return err
    try:
        body = json.loads(request.body.decode("utf-8") or "{}")
    except Exception:
        return JsonResponse({"sent": False, "error": "Invalid JSON"}, status=400)
    res = send_report_to_telegram(body)
    return JsonResponse(res, status=200 if res.get("sent") else 400)
