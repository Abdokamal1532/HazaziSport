"""GA4 Extra Reports: Day×Hour Heatmap, Source/Medium, UTM Campaigns & Key Events/Conversions."""

from __future__ import annotations

from contextlib import suppress
from typing import Any

_DAYS_AR = ["الأحد", "الإثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت"]


def fetch_ga4_extended_reports(post_fn: Any, sess: Any, prop_id: str, cur_r: dict[str, str], prv_r: dict[str, str]) -> dict[str, Any]:
    """Fetch previous-period daily trend, 7x8 heatmap, source/medium, UTM campaigns & conversions."""
    prev_daily: list[int] = []
    with suppress(Exception):
        p_raw = post_fn(sess, prop_id, "runReport", {
            "dateRanges": [prv_r], "dimensions": [{"name": "date"}],
            "metrics": [{"name": "activeUsers"}],
            "orderBys": [{"dimension": {"dimensionName": "date"}}],
        })
        prev_daily = [int(float(r["metricValues"][0].get("value", 0))) for r in p_raw.get("rows", [])]

    hm_grid = [[0 for _ in range(8)] for _ in range(7)]
    with suppress(Exception):
        h_raw = post_fn(sess, prop_id, "runReport", {
            "dateRanges": [cur_r],
            "dimensions": [{"name": "dayOfWeek"}, {"name": "hour"}],
            "metrics": [{"name": "sessions"}],
            "limit": 200,
        })
        for r in h_raw.get("rows", []):
            d_i = int(r["dimensionValues"][0].get("value", 0)) % 7
            hr = int(r["dimensionValues"][1].get("value", 0)) % 24
            hm_grid[d_i][hr // 3] += int(float(r["metricValues"][0].get("value", 0)))
    heatmap = [{"day": _DAYS_AR[i], "slots": hm_grid[i]} for i in range(7)]

    source_medium: list[dict[str, Any]] = []
    with suppress(Exception):
        sm_raw = post_fn(sess, prop_id, "runReport", {
            "dateRanges": [cur_r], "dimensions": [{"name": "sessionSourceMedium"}],
            "metrics": [{"name": "sessions"}, {"name": "activeUsers"}, {"name": "engagementRate"}], "limit": 12,
        })
        source_medium = [
            {
                "name": r["dimensionValues"][0].get("value", "(direct)"),
                "sessions": int(float(r["metricValues"][0].get("value", 0))),
                "users": int(float(r["metricValues"][1].get("value", 0))),
                "engagement": round(float(r["metricValues"][2].get("value", 0)) * 100, 1),
            }
            for r in sm_raw.get("rows", [])
        ]

    campaigns: list[dict[str, Any]] = []
    with suppress(Exception):
        c_raw = post_fn(sess, prop_id, "runReport", {
            "dateRanges": [cur_r], "dimensions": [{"name": "sessionCampaignName"}],
            "metrics": [{"name": "sessions"}, {"name": "activeUsers"}], "limit": 10,
        })
        campaigns = [
            {"name": r["dimensionValues"][0].get("value", "(not set)"), "sessions": int(float(r["metricValues"][0].get("value", 0))), "users": int(float(r["metricValues"][1].get("value", 0)))}
            for r in c_raw.get("rows", [])
        ]

    conversions = 0
    with suppress(Exception):
        cv_raw = post_fn(sess, prop_id, "runReport", {"dateRanges": [cur_r], "metrics": [{"name": "conversions"}]})
        if cv_raw.get("rows"):
            conversions = int(float(cv_raw["rows"][0]["metricValues"][0].get("value", 0)))

    return {
        "prev_daily": prev_daily,
        "heatmap": heatmap,
        "source_medium": source_medium,
        "campaigns": campaigns,
        "conversions": conversions,
    }
