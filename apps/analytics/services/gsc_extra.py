"""GSC Extra Reports: Search Types (Web/Image/News/Discover), Sitemaps Health & Rising/Falling Movers."""

from __future__ import annotations

from contextlib import suppress
from datetime import date
from typing import Any
from urllib.parse import quote


def fetch_gsc_extended(
    query_fn: Any,
    sess: Any,
    site_url: str,
    start_d: date,
    end_d: date,
    prev_start: date,
    prev_end: date,
    cur_queries: list[dict[str, Any]],
) -> dict[str, Any]:
    """Fetch Search Types breakdown, Sitemaps health, and Rising/Falling keyword movers."""
    # 1. Search Types (web, image, video, news, discover)
    search_types: list[dict[str, Any]] = []
    for stype, lbl in (("web", "بحث الويب"), ("image", "الصور"), ("news", "الأخبار"), ("discover", "Discover")):
        with suppress(Exception):
            rows = query_fn(sess, site_url, {"startDate": str(start_d), "endDate": str(end_d), "type": stype})
            if rows:
                r = rows[0]
                search_types.append({
                    "type": stype, "label": lbl,
                    "clicks": int(r.get("clicks", 0)),
                    "impressions": int(r.get("impressions", 0)),
                })

    # 2. Sitemaps status
    sitemaps: list[dict[str, Any]] = []
    with suppress(Exception):
        encoded = quote(site_url, safe="")
        sr = sess.get(f"https://www.googleapis.com/webmasters/v3/sites/{encoded}/sitemaps", timeout=10)
        if sr.status_code == 200:
            for sm in sr.json().get("sitemap", [])[:10]:
                submitted = sum(int(c.get("submitted") or 0) for c in sm.get("contents", []))
                indexed = sum(int(c.get("indexed") or 0) for c in sm.get("contents", []))
                sitemaps.append({
                    "path": sm.get("path", ""),
                    "last_submitted": str(sm.get("lastSubmitted") or "")[:10],
                    "warnings": int(sm.get("warnings") or 0),
                    "errors": int(sm.get("errors") or 0),
                    "submitted": submitted,
                    "indexed": indexed,
                })

    # 3. Rising & Falling keyword movers vs previous period
    prev_map: dict[str, tuple[int, float]] = {}
    with suppress(Exception):
        pq = query_fn(sess, site_url, {"startDate": str(prev_start), "endDate": str(prev_end), "dimensions": ["query"], "rowLimit": 80})
        for r in pq:
            prev_map[r["keys"][0]] = (int(r.get("clicks", 0)), round(float(r.get("position", 0)), 1))

    movers: list[dict[str, Any]] = []
    for q in cur_queries:
        p_clicks, p_pos = prev_map.get(q["query"], (0, 0.0))
        delta = q["clicks"] - p_clicks
        pos_delta = round(p_pos - q["position"], 1) if p_pos else 0.0
        if delta != 0 or pos_delta != 0:
            movers.append({
                "query": q["query"], "clicks": q["clicks"], "delta_clicks": delta,
                "position": q["position"], "delta_pos": pos_delta,
            })
    rising = sorted([m for m in movers if m["delta_clicks"] > 0 or m["delta_pos"] > 0], key=lambda x: (x["delta_clicks"], x["delta_pos"]), reverse=True)[:8]
    falling = sorted([m for m in movers if m["delta_clicks"] < 0 or m["delta_pos"] < 0], key=lambda x: (x["delta_clicks"], x["delta_pos"]))[:8]

    # 4. Ranking Tier Distribution
    tiers = {"top3": 0, "page1": 0, "quick_win": 0, "low": 0}
    for q in cur_queries:
        tiers[q["tier"]] = tiers.get(q["tier"], 0) + 1

    return {
        "search_types": search_types,
        "sitemaps": sitemaps,
        "rising": rising,
        "falling": falling,
        "tier_counts": tiers,
    }
