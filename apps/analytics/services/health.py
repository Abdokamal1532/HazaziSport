"""Site Health Services: PageSpeed Insights (Lab + CrUX Field Vitals + History) & Full Clarity."""

from __future__ import annotations

import logging
import os
from contextlib import suppress
from typing import Any

import httpx
from django.core.cache import cache
from django.utils import timezone

from apps.analytics.models import PageSpeedSnapshot

logger = logging.getLogger(__name__)
_TIMEOUT = 28.0


def _extract_crux(exp: dict[str, Any]) -> dict[str, Any]:
    metrics = (exp or {}).get("metrics") or {}
    if not metrics:
        return {"available": False, "overall": "—", "lcp": "—", "inp": "—", "cls": "—", "fcp": "—", "ttfb": "—"}

    def _fmt(key: str, div: float = 1.0, unit: str = "") -> str:
        val = (metrics.get(key) or {}).get("percentile")
        if val is None:
            return "—"
        return f"{round(float(val) / div, 2)}{unit}"

    return {
        "available": True,
        "overall": str(exp.get("overall_category") or "—"),
        "lcp": _fmt("LARGEST_CONTENTFUL_PAINT_MS", 1000.0, "s"),
        "inp": _fmt("INTERACTION_TO_NEXT_PAINT", 1.0, "ms"),
        "cls": _fmt("CUMULATIVE_LAYOUT_SHIFT_SCORE", 100.0, ""),
        "fcp": _fmt("FIRST_CONTENTFUL_PAINT_MS", 1000.0, "s"),
        "ttfb": _fmt("EXPERIMENTAL_TIME_TO_FIRST_BYTE", 1.0, "ms"),
    }


def _run_psi(url: str, strategy: str, api_key: str) -> dict[str, Any]:
    params: list[tuple[str, str]] = [
        ("url", url), ("strategy", strategy),
        ("category", "performance"), ("category", "accessibility"),
        ("category", "best-practices"), ("category", "seo"),
    ]
    if api_key:
        params.append(("key", api_key))
    resp = httpx.get("https://www.googleapis.com/pagespeedonline/v5/runPagespeed", params=params, timeout=_TIMEOUT)
    if resp.status_code != 200:
        raise RuntimeError(f"PSI ({strategy}) HTTP {resp.status_code}: {resp.text[:180]}")
    body = resp.json()
    lh = body.get("lighthouseResult", {})
    cats, audits = lh.get("categories", {}), lh.get("audits", {})

    def _score(key: str) -> int:
        val = (cats.get(key) or {}).get("score")
        return int(round(float(val) * 100)) if val is not None else 0

    def _audit(key: str) -> str:
        return str((audits.get(key) or {}).get("displayValue") or "—")

    opps: list[dict[str, Any]] = []
    for a in audits.values():
        det = a.get("details") or {}
        ms = det.get("overallSavingsMs") or 0
        if det.get("type") == "opportunity" and ms > 50:
            opps.append({"title": str(a.get("title") or "")[:90], "savings": str(a.get("displayValue") or f"{int(ms)} ms"), "ms": int(ms)})
    opps.sort(key=lambda x: x["ms"], reverse=True)

    return {
        "performance": _score("performance"), "accessibility": _score("accessibility"),
        "best_practices": _score("best-practices"), "seo": _score("seo"),
        "vitals": {
            "lcp": _audit("largest-contentful-paint"), "fcp": _audit("first-contentful-paint"),
            "cls": _audit("cumulative-layout-shift"), "tbt": _audit("total-blocking-time"), "si": _audit("speed-index"),
        },
        "crux": _extract_crux(body.get("loadingExperience") or body.get("originLoadingExperience") or {}),
        "opportunities": opps[:6],
    }


def get_pagespeed_history(url: str = "") -> list[dict[str, Any]]:
    qs = PageSpeedSnapshot.objects.all()
    if url:
        qs = qs.filter(url=url)
    return [
        {
            "date": timezone.localtime(s.created_at).strftime("%m-%d %H:%M"),
            "url": s.url, "mobile_perf": s.mobile_perf, "desktop_perf": s.desktop_perf,
            "mobile_seo": s.mobile_seo, "desktop_seo": s.desktop_seo, "mobile_lcp": s.mobile_lcp,
        }
        for s in reversed(list(qs[:12]))
    ]


def get_pagespeed_insights(target_url: str, force_refresh: bool = False) -> dict[str, Any]:
    """Run PageSpeed Insights (Mobile & Desktop + CrUX Field Vitals), save snapshot & return history."""
    clean_url = (target_url or "https://hazazisport-ui-ux-nine.vercel.app/").strip()
    cache_key = f"hz:analytics:psi_v3:{clean_url}"
    if not force_refresh and (cached := cache.get(cache_key)) is not None:
        return cached

    api_key = os.environ.get("PAGESPEED_API_KEY", "").strip()
    res: dict[str, Any] = {
        "connected": False, "url": clean_url, "mobile": None, "desktop": None,
        "history": get_pagespeed_history(clean_url), "error": "",
    }
    try:
        mobile = _run_psi(clean_url, "mobile", api_key)
        desktop = _run_psi(clean_url, "desktop", api_key)
        with suppress(Exception):
            PageSpeedSnapshot.objects.create(
                url=clean_url,
                mobile_perf=mobile["performance"], mobile_seo=mobile["seo"],
                desktop_perf=desktop["performance"], desktop_seo=desktop["seo"],
                mobile_lcp=mobile["vitals"]["lcp"][:32], desktop_lcp=desktop["vitals"]["lcp"][:32],
            )
        res = {
            "connected": True, "url": clean_url, "mobile": mobile, "desktop": desktop,
            "history": get_pagespeed_history(clean_url), "error": "",
            "fetched_at": timezone.localtime(timezone.now()).strftime("%H:%M:%S"),
        }
        cache.set(cache_key, res, 60 * 60)
    except Exception as exc:
        logger.warning("PageSpeed error: %s", exc)
        res["error"] = str(exc)
    return res


def get_clarity_insights(force_refresh: bool = False) -> dict[str, Any]:
    """Fetch ALL UX friction, scroll, script errors, devices, browsers, OS & popular pages from Clarity."""
    proj_id = os.environ.get("CLARITY_PROJECT_ID", "").strip()
    token = os.environ.get("CLARITY_API_TOKEN", "").strip()
    cache_key = f"hz:analytics:clarity_v3:{proj_id}"
    if not force_refresh and (cached := cache.get(cache_key)) is not None:
        return cached

    res: dict[str, Any] = {
        "connected": False, "project_id": proj_id, "error": "",
        "metrics": {
            "sessions": 0, "distinct_users": 0, "dead_clicks": 0, "rage_clicks": 0,
            "quickbacks": 0, "excessive_scroll": 0, "script_errors": 0, "scroll_depth": 0.0,
        },
        "breakdowns": {"devices": [], "browsers": [], "os_list": [], "popular_pages": []},
    }
    if not token:
        res["error"] = "CLARITY_API_TOKEN غير مضبوط في .env"
        return res

    try:
        resp = httpx.get(
            "https://www.clarity.ms/export-data/api/v1/project-live-insights",
            params={"numOfDays": "3"},
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            timeout=15.0,
        )
        if resp.status_code != 200:
            res["error"] = f"Clarity HTTP {resp.status_code}: {resp.text[:180]}"
            return res

        payload = resp.json()
        items = payload if isinstance(payload, list) else payload.get("data", [])
        metrics = dict(res["metrics"])
        breakdowns: dict[str, list[dict[str, Any]]] = {"devices": [], "browsers": [], "os_list": [], "popular_pages": []}

        for block in items:
            m_name = str(block.get("metricName") or "").lower()
            info_list = block.get("information") or []
            if not info_list:
                continue
            first = info_list[0]
            if "traffic" in m_name:
                metrics["sessions"] = int(first.get("totalSessionCount") or 0)
                metrics["distinct_users"] = int(first.get("distinctUserCount") or 0)
            elif "deadclick" in m_name:
                metrics["dead_clicks"] = int(first.get("sessionsCount") or 0)
            elif "rageclick" in m_name:
                metrics["rage_clicks"] = int(first.get("sessionsCount") or 0)
            elif "quickback" in m_name:
                metrics["quickbacks"] = int(first.get("sessionsCount") or 0)
            elif "excessivescroll" in m_name:
                metrics["excessive_scroll"] = int(first.get("sessionsCount") or 0)
            elif "scripterror" in m_name:
                metrics["script_errors"] = int(first.get("sessionsCount") or 0)
            elif "scroll" in m_name:
                metrics["scroll_depth"] = round(float(first.get("averageScrollDepth") or 0), 1)
            elif "device" in m_name:
                breakdowns["devices"] = [{"name": str(x.get("name") or ""), "count": int(x.get("sessionsCount") or 0)} for x in info_list[:6]]
            elif "browser" in m_name:
                breakdowns["browsers"] = [{"name": str(x.get("name") or ""), "count": int(x.get("sessionsCount") or 0)} for x in info_list[:6]]
            elif m_name == "os":
                breakdowns["os_list"] = [{"name": str(x.get("name") or ""), "count": int(x.get("sessionsCount") or 0)} for x in info_list[:6]]
            elif "popularpages" in m_name:
                breakdowns["popular_pages"] = [{"url": str(x.get("url") or ""), "visits": int(x.get("visitsCount") or 0)} for x in info_list[:10]]

        res = {
            "connected": True, "project_id": proj_id, "error": "",
            "metrics": metrics, "breakdowns": breakdowns,
            "fetched_at": timezone.localtime(timezone.now()).strftime("%H:%M:%S"),
        }
        cache.set(cache_key, res, 45 * 60)
    except Exception as exc:
        logger.warning("Clarity error: %s", exc)
        res["error"] = str(exc)
    return res
