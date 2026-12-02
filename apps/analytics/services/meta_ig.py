"""Instagram Business Account Graph API helper (auto-detected via linked Facebook Page)."""

from __future__ import annotations

from contextlib import suppress
from datetime import date
from typing import Any

import httpx

_API_VER = "v21.0"
_TIMEOUT = 10.0


def fetch_linked_instagram(page_id: str, token: str, start_d: date, end_d: date) -> dict[str, Any]:
    """Check if the Facebook Page has a linked Instagram Business Account and fetch full insights."""
    base_res: dict[str, Any] = {
        "linked": False,
        "username": "",
        "name": "",
        "followers": 0,
        "follows": 0,
        "media_count": 0,
        "reach": 0,
        "impressions": 0,
        "profile_views": 0,
        "reels_count": 0,
        "media": [],
        "demographics": {"age_gender": [], "countries": [], "note": ""},
        "note": "لا يوجد حساب Instagram Business مربوط بهذه الصفحة حالياً.",
    }
    try:
        r = httpx.get(
            f"https://graph.facebook.com/{_API_VER}/{page_id}",
            params={
                "fields": "instagram_business_account{id,username,name,followers_count,follows_count,media_count}",
                "access_token": token,
            },
            timeout=_TIMEOUT,
        )
        if r.status_code != 200:
            return base_res
        ig = (r.json() or {}).get("instagram_business_account")
        if not ig or not ig.get("id"):
            return base_res

        ig_id = ig["id"]
        ig_base = f"https://graph.facebook.com/{_API_VER}/{ig_id}"
        reach = impressions = profile_views = 0

        with suppress(Exception):
            ins = httpx.get(
                f"{ig_base}/insights",
                params={"metric": "reach,impressions,profile_views", "period": "day", "since": str(start_d), "until": str(end_d), "access_token": token},
                timeout=_TIMEOUT,
            )
            if ins.status_code == 200:
                for item in ins.json().get("data", []):
                    total = sum(int(v.get("value") or 0) for v in item.get("values", []) if isinstance(v.get("value"), (int, float)))
                    if item.get("name") == "reach":
                        reach = total
                    elif item.get("name") == "impressions":
                        impressions = total
                    elif item.get("name") == "profile_views":
                        profile_views = total

        media_list: list[dict[str, Any]] = []
        reels_count = 0
        with suppress(Exception):
            m_r = httpx.get(
                f"{ig_base}/media",
                params={"fields": "id,caption,media_type,media_product_type,like_count,comments_count,timestamp,permalink", "limit": 15, "access_token": token},
                timeout=_TIMEOUT,
            )
            if m_r.status_code == 200:
                for m in m_r.json().get("data", []):
                    is_reel = m.get("media_product_type") == "REELS" or m.get("media_type") == "VIDEO"
                    if is_reel:
                        reels_count += 1
                    media_list.append({
                        "date": str(m.get("timestamp") or "")[:10],
                        "caption": str(m.get("caption") or "منشور Instagram")[:110],
                        "type": "Reels" if is_reel else str(m.get("media_type") or "IMAGE"),
                        "likes": int(m.get("like_count") or 0),
                        "comments": int(m.get("comments_count") or 0),
                        "permalink": m.get("permalink", ""),
                    })

        return {
            "linked": True,
            "username": ig.get("username", ""),
            "name": ig.get("name", ""),
            "followers": int(ig.get("followers_count") or 0),
            "follows": int(ig.get("follows_count") or 0),
            "media_count": int(ig.get("media_count") or 0),
            "reach": reach,
            "impressions": impressions,
            "profile_views": profile_views,
            "reels_count": reels_count,
            "media": media_list,
            "note": "",
        }
    except Exception:
        return base_res
