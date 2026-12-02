"""Google Analytics 4 (GA4 Data API v1beta) Realtime & Full-Depth Deep-Dive service."""

from __future__ import annotations

import logging
import os
from datetime import date, timedelta
from typing import Any

from django.core.cache import cache
from django.utils import timezone

from apps.analytics.services.ga4_extra import fetch_ga4_extended_reports
from apps.analytics.services.google_auth import calc_growth, format_duration, get_google_session

logger = logging.getLogger(__name__)
_SCOPES = ["https://www.googleapis.com/auth/analytics.readonly"]
_TIMEOUT = 12


def _ga4_post(session: Any, prop_id: str, endpoint: str, body: dict[str, Any]) -> dict[str, Any]:
    url = f"https://analyticsdata.googleapis.com/v1beta/properties/{prop_id}:{endpoint}"
    resp = session.post(url, json=body, timeout=_TIMEOUT)
    if resp.status_code != 200:
        raise RuntimeError(f"GA4 HTTP {resp.status_code}: {resp.text[:220]}")
    return resp.json()


def _dim_report(sess: Any, prop_id: str, dr: dict[str, str], dim: str, limit: int = 10) -> list[dict[str, Any]]:
    raw = _ga4_post(sess, prop_id, "runReport", {
        "dateRanges": [dr],
        "dimensions": [{"name": dim}],
        "metrics": [{"name": "activeUsers"}, {"name": "sessions"}],
        "limit": limit,
    })
    return [
        {
            "name": r["dimensionValues"][0].get("value", "") or "أخرى",
            "users": int(float(r["metricValues"][0].get("value", 0))),
            "sessions": int(float(r["metricValues"][1].get("value", 0))),
        }
        for r in raw.get("rows", [])
    ]


def get_ga4_realtime(force_refresh: bool = False) -> dict[str, Any]:
    """Fetch live active users, top active pages & countries from GA4 Realtime API."""
    prop_id = os.environ.get("GA4_PROPERTY_ID", "").strip()
    cache_key = f"hz:analytics:ga4:rt:{prop_id}"
    if not force_refresh and (cached := cache.get(cache_key)) is not None:
        return cached

    res: dict[str, Any] = {"connected": False, "active_users": 0, "top_pages": [], "countries": [], "error": ""}
    if not prop_id:
        res["error"] = "GA4_PROPERTY_ID غير مضبوط في .env"
        return res
    try:
        sess, auth_err = get_google_session(_SCOPES)
        if not sess:
            res["error"] = auth_err
            return res
        tot = _ga4_post(sess, prop_id, "runRealtimeReport", {"metrics": [{"name": "activeUsers"}]})
        active = sum(int(r["metricValues"][0].get("value", 0)) for r in tot.get("rows", []))

        pages_raw = _ga4_post(sess, prop_id, "runRealtimeReport", {
            "dimensions": [{"name": "unifiedScreenName"}], "metrics": [{"name": "activeUsers"}], "limit": 8,
        })
        top_pages = [
            {"title": r["dimensionValues"][0].get("value", ""), "users": int(r["metricValues"][0].get("value", 0))}
            for r in pages_raw.get("rows", [])
        ]
        geo_raw = _ga4_post(sess, prop_id, "runRealtimeReport", {
            "dimensions": [{"name": "country"}], "metrics": [{"name": "activeUsers"}], "limit": 8,
        })
        countries = [
            {"country": r["dimensionValues"][0].get("value", ""), "users": int(r["metricValues"][0].get("value", 0))}
            for r in geo_raw.get("rows", [])
        ]
        res = {"connected": True, "active_users": active, "top_pages": top_pages, "countries": countries, "error": ""}
        cache.set(cache_key, res, 45)
    except Exception as exc:
        logger.warning("GA4 realtime error: %s", exc)
        res["error"] = str(exc)
    return res


def get_ga4_deep_dive(start_d: date, end_d: date, force_refresh: bool = False) -> dict[str, Any]:
    """Full GA4 report: KPIs + growth, daily trend, channels, top pages, landing pages, events, browsers, OS, geo & devices."""
    prop_id = os.environ.get("GA4_PROPERTY_ID", "").strip()
    cache_key = f"hz:analytics:ga4:deep_v2:{prop_id}:{start_d}:{end_d}"
    if not force_refresh and (cached := cache.get(cache_key)) is not None:
        return cached

    empty: dict[str, Any] = {
        "connected": False, "error": "", "start_date": str(start_d), "end_date": str(end_d),
        "kpis": {"active_users": 0, "new_users": 0, "sessions": 0, "pageviews": 0, "engagement_rate": 0.0, "bounce_rate": 0.0, "avg_duration": "0ث", "events_count": 0},
        "growth": {}, "daily": [], "channels": [], "top_pages": [], "landing_pages": [],
        "events": [], "countries": [], "devices": [], "browsers": [], "os_list": [], "new_vs_returning": [],
    }
    if not prop_id:
        empty["error"] = "GA4_PROPERTY_ID غير مضبوط في .env"
        return empty
    try:
        sess, auth_err = get_google_session(_SCOPES)
        if not sess:
            empty["error"] = auth_err
            return empty

        span = max(1, (end_d - start_d).days + 1)
        prev_end = start_d - timedelta(days=1)
        prev_start = prev_end - timedelta(days=span - 1)
        cur_r = {"startDate": str(start_d), "endDate": str(end_d)}
        prv_r = {"startDate": str(prev_start), "endDate": str(prev_end)}

        ov = _ga4_post(sess, prop_id, "runReport", {
            "dateRanges": [cur_r, prv_r],
            "metrics": [
                {"name": "activeUsers"}, {"name": "newUsers"}, {"name": "sessions"},
                {"name": "screenPageViews"}, {"name": "engagementRate"}, {"name": "averageSessionDuration"}, {"name": "eventCount"},
            ],
        })
        rows = ov.get("rows", [])
        c_m = [float(v.get("value", 0)) for v in rows[0]["metricValues"]] if len(rows) > 0 else [0] * 7
        p_m = [float(v.get("value", 0)) for v in rows[1]["metricValues"]] if len(rows) > 1 else [0] * 7
        eng_pct = round(c_m[4] * 100, 1)

        d_raw = _ga4_post(sess, prop_id, "runReport", {
            "dateRanges": [cur_r], "dimensions": [{"name": "date"}],
            "metrics": [{"name": "activeUsers"}, {"name": "sessions"}, {"name": "screenPageViews"}],
            "orderBys": [{"dimension": {"dimensionName": "date"}}],
        })
        daily = [
            {
                "date": f"{r['dimensionValues'][0]['value'][:4]}-{r['dimensionValues'][0]['value'][4:6]}-{r['dimensionValues'][0]['value'][6:]}",
                "users": int(float(r["metricValues"][0].get("value", 0))),
                "sessions": int(float(r["metricValues"][1].get("value", 0))),
                "views": int(float(r["metricValues"][2].get("value", 0))),
            }
            for r in d_raw.get("rows", []) if len(r["dimensionValues"][0].get("value", "")) == 8
        ]

        ch_raw = _ga4_post(sess, prop_id, "runReport", {
            "dateRanges": [cur_r], "dimensions": [{"name": "sessionDefaultChannelGroup"}],
            "metrics": [{"name": "sessions"}, {"name": "activeUsers"}, {"name": "engagementRate"}], "limit": 10,
        })
        channels = [
            {
                "channel": r["dimensionValues"][0].get("value", "Direct"),
                "sessions": int(float(r["metricValues"][0].get("value", 0))),
                "users": int(float(r["metricValues"][1].get("value", 0))),
                "engagement": round(float(r["metricValues"][2].get("value", 0)) * 100, 1),
            }
            for r in ch_raw.get("rows", [])
        ]

        pg_raw = _ga4_post(sess, prop_id, "runReport", {
            "dateRanges": [cur_r], "dimensions": [{"name": "pagePath"}, {"name": "pageTitle"}],
            "metrics": [{"name": "screenPageViews"}, {"name": "activeUsers"}, {"name": "userEngagementDuration"}], "limit": 25,
        })
        top_pages = [
            {
                "path": r["dimensionValues"][0].get("value", "/"),
                "title": r["dimensionValues"][1].get("value", "")[:90],
                "views": int(float(r["metricValues"][0].get("value", 0))),
                "users": int(float(r["metricValues"][1].get("value", 0))),
                "avg_engagement": format_duration(float(r["metricValues"][2].get("value", 0)) / max(1, int(float(r["metricValues"][1].get("value", 0))))),
            }
            for r in pg_raw.get("rows", [])
        ]

        lp_raw = _ga4_post(sess, prop_id, "runReport", {
            "dateRanges": [cur_r], "dimensions": [{"name": "landingPagePlusQueryString"}],
            "metrics": [{"name": "sessions"}, {"name": "activeUsers"}, {"name": "engagementRate"}], "limit": 12,
        })
        landing_pages = [
            {
                "path": r["dimensionValues"][0].get("value", "/"),
                "sessions": int(float(r["metricValues"][0].get("value", 0))),
                "users": int(float(r["metricValues"][1].get("value", 0))),
                "engagement": round(float(r["metricValues"][2].get("value", 0)) * 100, 1),
            }
            for r in lp_raw.get("rows", [])
        ]

        ev_raw = _ga4_post(sess, prop_id, "runReport", {
            "dateRanges": [cur_r], "dimensions": [{"name": "eventName"}],
            "metrics": [{"name": "eventCount"}, {"name": "totalUsers"}], "limit": 12,
        })
        events = [
            {"event": r["dimensionValues"][0].get("value", ""), "count": int(float(r["metricValues"][0].get("value", 0))), "users": int(float(r["metricValues"][1].get("value", 0)))}
            for r in ev_raw.get("rows", [])
        ]

        geo_c_raw = _ga4_post(sess, prop_id, "runReport", {
            "dateRanges": [cur_r], "dimensions": [{"name": "countryId"}, {"name": "country"}],
            "metrics": [{"name": "activeUsers"}, {"name": "sessions"}], "limit": 25,
        })
        tot_geo_u = max(1, sum(int(float(r["metricValues"][0].get("value", 0))) for r in geo_c_raw.get("rows", [])))
        countries = [
            {
                "code": (r["dimensionValues"][0].get("value", "") or "XX").upper(),
                "country": r["dimensionValues"][1].get("value", ""),
                "name": r["dimensionValues"][1].get("value", ""),
                "users": int(float(r["metricValues"][0].get("value", 0))),
                "count": int(float(r["metricValues"][0].get("value", 0))),
                "sessions": int(float(r["metricValues"][1].get("value", 0))),
                "pct": round(int(float(r["metricValues"][0].get("value", 0))) / tot_geo_u * 100, 1),
            }
            for r in geo_c_raw.get("rows", [])
        ]
        devices = [{"device": x["name"], "users": x["users"], "sessions": x["sessions"]} for x in _dim_report(sess, prop_id, cur_r, "deviceCategory", 5)]
        browsers = _dim_report(sess, prop_id, cur_r, "browser", 8)
        os_list = _dim_report(sess, prop_id, cur_r, "operatingSystem", 8)
        nvr = _dim_report(sess, prop_id, cur_r, "newVsReturning", 4)

        ext = fetch_ga4_extended_reports(_ga4_post, sess, prop_id, cur_r, prv_r)
        for i, row in enumerate(daily):
            row["prev_users"] = ext["prev_daily"][i] if i < len(ext["prev_daily"]) else 0

        data = {
            "connected": True, "error": "", "fetched_at": timezone.localtime(timezone.now()).strftime("%H:%M:%S"),
            "start_date": str(start_d), "end_date": str(end_d),
            "kpis": {
                "active_users": int(c_m[0]), "new_users": int(c_m[1]),
                "returning_users": max(0, int(c_m[0]) - int(c_m[1])),
                "sessions": int(c_m[2]), "pageviews": int(c_m[3]),
                "engagement_rate": eng_pct, "bounce_rate": round(max(0.0, 100.0 - eng_pct), 1),
                "avg_duration": format_duration(c_m[5]), "events_count": int(c_m[6]),
                "conversions": ext["conversions"],
            },
            "growth": {
                "users": calc_growth(c_m[0], p_m[0]),
                "sessions": calc_growth(c_m[2], p_m[2]),
                "pageviews": calc_growth(c_m[3], p_m[3]),
            },
            "daily": daily, "channels": channels, "top_pages": top_pages, "landing_pages": landing_pages,
            "events": events, "countries": countries, "devices": devices, "browsers": browsers,
            "os_list": os_list, "new_vs_returning": nvr,
            "heatmap": ext["heatmap"], "source_medium": ext["source_medium"], "campaigns": ext["campaigns"],
        }
        cache.set(cache_key, data, 30 * 60)
        return data
    except Exception as exc:
        logger.warning("GA4 deep dive error: %s", exc)
        empty["error"] = str(exc)
        return empty
