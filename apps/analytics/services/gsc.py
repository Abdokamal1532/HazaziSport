"""Google Search Console (GSC Webmasters v3) SEO Analytics & Quick-Win Keywords service."""

from __future__ import annotations

import logging
import os
from datetime import date, timedelta
from typing import Any
from urllib.parse import quote

from django.core.cache import cache
from django.utils import timezone

from apps.analytics.services.google_auth import calc_growth, get_google_session
from apps.analytics.services.gsc_extra import fetch_gsc_extended

logger = logging.getLogger(__name__)
_SCOPES = ["https://www.googleapis.com/auth/webmasters.readonly"]
_TIMEOUT = 12


def _gsc_query(session: Any, site_url: str, body: dict[str, Any]) -> list[dict[str, Any]]:
    encoded = quote(site_url, safe="")
    url = f"https://www.googleapis.com/webmasters/v3/sites/{encoded}/searchAnalytics/query"
    resp = session.post(url, json=body, timeout=_TIMEOUT)
    if resp.status_code != 200:
        raise RuntimeError(f"GSC HTTP {resp.status_code}: {resp.text[:220]}")
    return resp.json().get("rows", [])


def _position_tier(pos: float) -> str:
    if pos <= 3.5:
        return "top3"
    if pos <= 10.5:
        return "page1"
    if pos <= 20.5:
        return "quick_win"
    return "low"


def get_gsc_deep_dive(start_d: date, end_d: date, force_refresh: bool = False) -> dict[str, Any]:
    """Fetch GSC clicks, impressions, CTR, avg position, daily trend, keywords, quick wins & pages."""
    site_url = os.environ.get("GSC_SITE_URL", "").strip()
    cache_key = f"hz:analytics:gsc:deep:{site_url}:{start_d}:{end_d}"
    if not force_refresh and (cached := cache.get(cache_key)) is not None:
        return cached

    empty: dict[str, Any] = {
        "connected": False, "error": "", "site_url": site_url, "start_date": str(start_d), "end_date": str(end_d),
        "kpis": {"clicks": 0, "impressions": 0, "ctr": 0.0, "position": 0.0},
        "growth": {}, "daily": [], "queries": [], "quick_wins": [], "pages": [], "countries": [], "devices": [],
    }
    if not site_url:
        empty["error"] = "GSC_SITE_URL غير مضبوط في .env"
        return empty

    try:
        sess, auth_err = get_google_session(_SCOPES)
        if not sess:
            empty["error"] = auth_err
            return empty

        span = max(1, (end_d - start_d).days + 1)
        prev_end = start_d - timedelta(days=1)
        prev_start = prev_end - timedelta(days=span - 1)

        cur_tot = _gsc_query(sess, site_url, {"startDate": str(start_d), "endDate": str(end_d)})
        prv_tot = _gsc_query(sess, site_url, {"startDate": str(prev_start), "endDate": str(prev_end)})
        c_row = cur_tot[0] if cur_tot else {}
        p_row = prv_tot[0] if prv_tot else {}

        clicks = int(c_row.get("clicks", 0))
        impr = int(c_row.get("impressions", 0))
        ctr = round(float(c_row.get("ctr", 0)) * 100, 2)
        pos = round(float(c_row.get("position", 0)), 1)

        daily_raw = _gsc_query(sess, site_url, {"startDate": str(start_d), "endDate": str(end_d), "dimensions": ["date"]})
        daily = [
            {
                "date": r["keys"][0],
                "clicks": int(r.get("clicks", 0)),
                "impressions": int(r.get("impressions", 0)),
                "ctr": round(float(r.get("ctr", 0)) * 100, 2),
                "position": round(float(r.get("position", 0)), 1),
            }
            for r in daily_raw
        ]

        q_raw = _gsc_query(sess, site_url, {"startDate": str(start_d), "endDate": str(end_d), "dimensions": ["query"], "rowLimit": 50})
        queries = []
        for r in q_raw:
            p_val = round(float(r.get("position", 0)), 1)
            queries.append({
                "query": r["keys"][0],
                "clicks": int(r.get("clicks", 0)),
                "impressions": int(r.get("impressions", 0)),
                "ctr": round(float(r.get("ctr", 0)) * 100, 2),
                "position": p_val,
                "tier": _position_tier(p_val),
            })
        quick_wins = [q for q in queries if 4.0 <= q["position"] <= 20.5 and q["impressions"] >= 20][:15]

        p_raw = _gsc_query(sess, site_url, {"startDate": str(start_d), "endDate": str(end_d), "dimensions": ["page"], "rowLimit": 25})
        pages = [
            {
                "page": r["keys"][0],
                "clicks": int(r.get("clicks", 0)),
                "impressions": int(r.get("impressions", 0)),
                "ctr": round(float(r.get("ctr", 0)) * 100, 2),
                "position": round(float(r.get("position", 0)), 1),
            }
            for r in p_raw
        ]

        c_raw = _gsc_query(sess, site_url, {"startDate": str(start_d), "endDate": str(end_d), "dimensions": ["country"], "rowLimit": 12})
        countries = [
            {"country": r["keys"][0].upper(), "clicks": int(r.get("clicks", 0)), "impressions": int(r.get("impressions", 0))}
            for r in c_raw
        ]

        d_raw = _gsc_query(sess, site_url, {"startDate": str(start_d), "endDate": str(end_d), "dimensions": ["device"], "rowLimit": 5})
        devices = [
            {"device": r["keys"][0], "clicks": int(r.get("clicks", 0)), "impressions": int(r.get("impressions", 0))}
            for r in d_raw
        ]

        ext = fetch_gsc_extended(_gsc_query, sess, site_url, start_d, end_d, prev_start, prev_end, queries)
        data = {
            "connected": True, "error": "", "fetched_at": timezone.localtime(timezone.now()).strftime("%H:%M:%S"),
            "site_url": site_url, "start_date": str(start_d), "end_date": str(end_d),
            "kpis": {"clicks": clicks, "impressions": impr, "ctr": ctr, "position": pos},
            "growth": {
                "clicks": calc_growth(clicks, float(p_row.get("clicks", 0))),
                "impressions": calc_growth(impr, float(p_row.get("impressions", 0))),
            },
            "daily": daily, "queries": queries, "quick_wins": quick_wins, "pages": pages,
            "countries": countries, "devices": devices, **ext,
        }
        cache.set(cache_key, data, 30 * 60)
        return data
    except Exception as exc:
        logger.warning("GSC deep dive error: %s", exc)
        empty["error"] = str(exc)
        return empty
