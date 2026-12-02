"""Enterprise Meta / Facebook + Instagram Graph API v21.0 Analytics Service."""

from __future__ import annotations

import logging
import os
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from datetime import date, datetime, timedelta
from typing import Any

import httpx
from django.core.cache import cache
from django.utils import timezone

from apps.analytics.countries import COUNTRY_NAMES_AR
from apps.analytics.geo import country_code_to_flag
from apps.analytics.services.google_auth import calc_growth
from apps.analytics.services.meta_ig import fetch_linked_instagram

logger = logging.getLogger(__name__)
_API_VER = "v21.0"
_TIMEOUT = 12.0

_PAGE_METRICS = [
    "page_total_media_view_unique", "page_media_view", "page_views_total",
    "page_post_engagements", "page_daily_follows", "page_daily_unfollows_unique",
    "page_video_views",
]
_REACTION_METRICS = [
    "page_actions_post_reactions_like_total", "page_actions_post_reactions_love_total",
    "page_actions_post_reactions_wow_total", "page_actions_post_reactions_haha_total",
    "page_actions_post_reactions_sorry_total", "page_actions_post_reactions_anger_total",
]
_DAYS_AR = ["الإثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]


def _fetch_insights_safe(base: str, metrics: list[str], start_d: date, end_d: date, token: str) -> tuple[dict[str, list[dict[str, Any]]], list[str]]:
    """Fetch a list of metrics cleanly; fall back per-metric if Graph API rejects any deprecated metric."""
    found: dict[str, list[dict[str, Any]]] = {}
    unavailable: list[str] = []
    r = httpx.get(
        f"{base}/insights",
        params={"metric": ",".join(metrics), "period": "day", "since": str(start_d), "until": str(end_d), "access_token": token},
        timeout=_TIMEOUT,
    )
    if r.status_code == 200:
        for item in r.json().get("data", []):
            found[item.get("name", "")] = item.get("values", [])
        return found, unavailable

    # Fallback: fetch individually IN PARALLEL so it finishes in ~1.5s instead of 20s+
    def _one(m: str) -> tuple[str, list[dict[str, Any]] | None]:
        with suppress(Exception):
            mr = httpx.get(
                f"{base}/insights",
                params={"metric": m, "period": "day", "since": str(start_d), "until": str(end_d), "access_token": token},
                timeout=4.0,
            )
            if mr.status_code == 200 and mr.json().get("data"):
                return m, mr.json()["data"][0].get("values", [])
        return m, None

    with ThreadPoolExecutor(max_workers=6) as pool:
        for m_name, vals in pool.map(_one, metrics):
            if vals is not None:
                found[m_name] = vals
            else:
                unavailable.append(m_name)
    return found, unavailable


def _sum_vals(vals: list[dict[str, Any]]) -> int:
    return sum(int(v.get("value") or 0) for v in vals if isinstance(v.get("value"), (int, float)))


def _detect_post_type(p: dict[str, Any]) -> str:
    att = ((p.get("attachments") or {}).get("data") or [{}])[0]
    mtype = str(att.get("media_type") or p.get("status_type") or "").lower()
    if "video" in mtype:
        return "video"
    if "photo" in mtype or "album" in mtype:
        return "photo"
    if "link" in mtype or "share" in mtype:
        return "link"
    return "text"


def get_meta_deep_dive(start_d: date, end_d: date, force_refresh: bool = False) -> dict[str, Any]:
    """Fetch 100% of available Meta Page & Instagram metrics with period comparison & heatmap."""
    page_id = os.environ.get("META_PAGE_ID", "").strip()
    token = os.environ.get("META_PAGE_ACCESS_TOKEN", "").strip()
    cache_key = f"hz:analytics:meta:enterprise_v4:{page_id}:{start_d}:{end_d}"
    if not force_refresh and (cached := cache.get(cache_key)) is not None:
        return cached

    now_str = timezone.localtime(timezone.now()).strftime("%H:%M:%S")
    empty: dict[str, Any] = {
        "connected": False, "error": "", "page_name": "", "fetched_at": now_str,
        "start_date": str(start_d), "end_date": str(end_d),
        "kpis": {}, "growth": {}, "daily": [], "reactions": {}, "audience": {"countries": [], "cities": [], "demographics_note": ""},
        "post_types": [], "heatmap": [], "top_posts": [], "worst_posts": [], "posts": [],
        "instagram": {"linked": False, "note": ""}, "unavailable_metrics": [],
    }
    if not page_id or not token:
        empty["error"] = "META_PAGE_ID أو META_PAGE_ACCESS_TOKEN غير مضبوط في .env"
        return empty

    try:
        base = f"https://graph.facebook.com/{_API_VER}/{page_id}"
        info_r = httpx.get(base, params={"fields": "name,followers_count,fan_count,category,link", "access_token": token}, timeout=_TIMEOUT)
        if info_r.status_code != 200:
            empty["error"] = f"Meta HTTP {info_r.status_code}: {info_r.text[:240]}"
            return empty
        info = info_r.json()
        followers = int(info.get("followers_count") or 0)
        fans = int(info.get("fan_count") or 0)

        span = max(1, (end_d - start_d).days + 1)
        prev_end = start_d - timedelta(days=1)
        prev_start = prev_end - timedelta(days=span - 1)

        def _fetch_aud() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
            ac, act = [], []
            with suppress(Exception):
                ar = httpx.get(f"{base}/insights", params={"metric": "page_fans_country,page_fans_city", "period": "lifetime", "access_token": token}, timeout=6.0)
                if ar.status_code == 200:
                    for item in ar.json().get("data", []):
                        val_dict = (item.get("values") or [{}])[-1].get("value") or {}
                        if isinstance(val_dict, dict):
                            if item.get("name") == "page_fans_country":
                                tot_c = max(1, sum(val_dict.values()))
                                ac = [{"code": cc.upper(), "flag": country_code_to_flag(cc), "name": COUNTRY_NAMES_AR.get(cc.upper(), cc.upper()), "count": int(cnt), "pct": round(cnt / tot_c * 100, 1)} for cc, cnt in sorted(val_dict.items(), key=lambda x: x[1], reverse=True)[:25]]
                            elif item.get("name") == "page_fans_city":
                                act = [{"city": k, "count": int(v)} for k, v in sorted(val_dict.items(), key=lambda x: x[1], reverse=True)[:12]]
            return ac, act

        def _fetch_posts_raw() -> list[dict[str, Any]]:
            p_fields = "id,message,created_time,permalink_url,status_type,attachments{media_type},shares,reactions.summary(true),comments.summary(true),insights.metric(post_media_view)"
            with suppress(Exception):
                pr = httpx.get(f"{base}/posts", params={"fields": p_fields, "limit": 40, "access_token": token}, timeout=8.0)
                if pr.status_code == 200:
                    return pr.json().get("data", [])
            return []

        with ThreadPoolExecutor(max_workers=6) as pool:
            f_cur = pool.submit(_fetch_insights_safe, base, _PAGE_METRICS, start_d, end_d, token)
            f_prv = pool.submit(_fetch_insights_safe, base, _PAGE_METRICS[:4], prev_start, prev_end, token)
            f_rea = pool.submit(_fetch_insights_safe, base, _REACTION_METRICS, start_d, end_d, token)
            f_aud, f_pst, f_ig = pool.submit(_fetch_aud), pool.submit(_fetch_posts_raw), pool.submit(fetch_linked_instagram, page_id, token, start_d, end_d)
            cur_ins, unavail = f_cur.result()
            prv_ins, _ = f_prv.result()
            reac_ins, reac_unavail = f_rea.result()
            aud_countries, aud_cities = f_aud.result()
            raw_posts, ig_data = f_pst.result(), f_ig.result()
        unavail.extend(reac_unavail)

        by_day: dict[str, dict[str, int]] = defaultdict(lambda: {"reach": 0, "impressions": 0, "views": 0, "post_reach": 0, "engagements": 0, "video_views": 0})
        day_map = {"page_total_media_view_unique": "reach", "page_media_view": "impressions", "page_views_total": "views", "page_post_engagements": "engagements", "page_video_views": "video_views"}
        for m_key, col in day_map.items():
            for v in cur_ins.get(m_key, []):
                d_lbl = str(v.get("end_time") or "")[:10]
                if d_lbl and isinstance(v.get("value"), (int, float)):
                    by_day[d_lbl][col] = int(v["value"])

        r_keys = ["like", "love", "wow", "haha", "sorry", "anger"]
        reactions = {k: _sum_vals(reac_ins.get(f"page_actions_post_reactions_{k}_total", [])) for k in r_keys}

        posts: list[dict[str, Any]] = []
        type_agg: dict[str, dict[str, Any]] = defaultdict(lambda: {"count": 0, "interactions": 0, "er_sum": 0.0})
        hm_grid = [[0 for _ in range(8)] for _ in range(7)]

        for p in raw_posts:
                reac = int(((p.get("reactions") or {}).get("summary") or {}).get("total_count") or 0)
                comm = int(((p.get("comments") or {}).get("summary") or {}).get("total_count") or 0)
                sh = int((p.get("shares") or {}).get("count") or 0)
                p_ins = ((p.get("insights") or {}).get("data") or [{}])[0]
                p_reach = int(((p_ins.get("values") or [{}])[0].get("value")) or 0)
                inter = reac + comm + sh
                er = round((inter / followers) * 100, 2) if followers else 0.0
                ptype = _detect_post_type(p)
                type_agg[ptype]["count"] += 1
                type_agg[ptype]["interactions"] += inter
                type_agg[ptype]["er_sum"] += er

                ct_raw = str(p.get("created_time") or "")
                p_day = ct_raw[:10]
                if p_day and str(start_d) <= p_day <= str(end_d):
                    by_day[p_day]["post_reach"] += p_reach
                with suppress(Exception):
                    dt = datetime.fromisoformat(ct_raw.replace("Z", "+00:00"))
                    hm_grid[dt.weekday()][dt.hour // 3] += max(1, inter)

                posts.append({
                    "id": p.get("id", ""), "created_time": p_day, "created_hm": ct_raw[11:16],
                    "type": ptype, "message": str(p.get("message") or "منشور وسائط / صورة")[:140],
                    "permalink_url": p.get("permalink_url", ""), "post_reach": p_reach,
                    "reactions": reac, "comments": comm, "shares": sh, "interactions": inter, "engagement_rate": er,
                })
        daily = [{"date": d, **by_day[d]} for d in sorted(by_day)]

        type_labels = {"photo": "صورة", "video": "فيديو", "link": "رابط", "text": "نص"}
        post_types = [
            {"type": k, "label": type_labels.get(k, k), "count": v["count"], "interactions": v["interactions"], "avg_er": round(v["er_sum"] / max(1, v["count"]), 2)}
            for k, v in type_agg.items()
        ]
        heatmap = [{"day": _DAYS_AR[d_i], "slots": hm_grid[d_i]} for d_i in range(7)]
        sorted_posts = sorted(posts, key=lambda x: x["interactions"], reverse=True)

        reach_v, impr_v, views_v, eng_v = _sum_vals(cur_ins.get("page_total_media_view_unique", [])), _sum_vals(cur_ins.get("page_media_view", [])), _sum_vals(cur_ins.get("page_views_total", [])), _sum_vals(cur_ins.get("page_post_engagements", []))
        new_f, unf = _sum_vals(cur_ins.get("page_daily_follows", [])), _sum_vals(cur_ins.get("page_daily_unfollows_unique", []))
        clicks_v, vid_v, neg_v = _sum_vals(cur_ins.get("page_total_actions", [])), _sum_vals(cur_ins.get("page_video_views", [])), _sum_vals(cur_ins.get("page_negative_feedback", []))

        data = {
            "connected": True, "error": "", "page_name": info.get("name", ""), "page_category": info.get("category", ""),
            "fetched_at": now_str, "start_date": str(start_d), "end_date": str(end_d),
            "kpis": {
                "followers": followers, "fans": fans, "new_follows": new_f, "unfollows": unf, "net_growth": new_f - unf,
                "reach": reach_v, "impressions": impr_v, "page_views": views_v, "engagements": eng_v,
                "page_impressions": impr_v, "page_views_total": views_v, "page_post_engagements": eng_v,
                "action_clicks": clicks_v, "video_views": vid_v, "negative_feedback": neg_v,
                "avg_post_engagement": round(sum(p["engagement_rate"] for p in posts) / len(posts), 2) if posts else 0.0,
            },
            "growth": {
                "reach": calc_growth(reach_v, _sum_vals(prv_ins.get("page_total_media_view_unique", []))),
                "impressions": calc_growth(impr_v, _sum_vals(prv_ins.get("page_media_view", []))),
                "page_views": calc_growth(views_v, _sum_vals(prv_ins.get("page_views_total", []))),
                "engagements": calc_growth(eng_v, _sum_vals(prv_ins.get("page_post_engagements", []))),
            },
            "daily": daily, "reactions": reactions,
            "audience": {
                "countries": aud_countries, "cities": aud_cities,
                "demographics_note": "ملاحظة رسمية من Meta: مقياس العمر والجنس لصفحات Facebook (page_fans_gender_age) تم إيقافه رسمياً في Graph API v19+ ويُعرض عبر Instagram عند ربط الحساب.",
            },
            "post_types": post_types, "heatmap": heatmap,
            "top_posts": sorted_posts[:5], "worst_posts": list(reversed(sorted_posts[-5:])) if len(sorted_posts) >= 5 else [],
            "posts": posts,
            "instagram": ig_data,
            "unavailable_metrics": sorted(set(unavail)),
        }
        cache.set(cache_key, data, 30 * 60)
        return data
    except Exception as exc:
        logger.warning("Meta enterprise error: %s", exc)
        empty["error"] = str(exc)
        return empty
