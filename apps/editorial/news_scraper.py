"""Yalla Shoot (ysscores.com) Multi-Page News Scraper & Structured Article Parser."""

from __future__ import annotations

import json
import re
from contextlib import suppress
from html import unescape
from typing import Any
from urllib.parse import unquote, urljoin

import httpx

YS_NEWS_BASE = "https://www.ysscores.com/ar/news"
YS_NEWS_API = "https://www.ysscores.com/ar/get_news_more"
YS_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "ar,en-US;q=0.9,en;q=0.8",
}

_SKIP_HEADINGS = {"أقسام الخبر", "البطولات", "الأندية", "اللاعب", "اللاعبون", "عرض التعليقات", "التعليقات", "أخبار ذات صلة"}


def _strip_tags(html_s: str) -> str:
    txt = re.sub(r"<script[\s\S]*?</script>", " ", html_s, flags=re.I)
    txt = re.sub(r"<style[\s\S]*?</style>", " ", txt, flags=re.I)
    txt = re.sub(r"<[^>]+>", " ", txt)
    return re.sub(r"\s+", " ", unescape(txt)).strip()


def normalize_ys_url(url: str) -> str:
    """Normalize article URL by decoding percent-encoded Arabic slugs & stripping query/fragment."""
    clean = unquote((url or "").strip()).split("#")[0].split("?")[0].rstrip("/")
    return clean[:500]


def extract_ys_id(url: str) -> int:
    m = re.search(r"/ar/news/(\d+)", url or "")
    return int(m.group(1)) if m else 0


def _extract_html_hero_urls(client: httpx.Client) -> list[tuple[int, str]]:
    """Collect hero/featured & latest article URLs from /ar/news HTML (excludes promo/app links)."""
    r = client.get(YS_NEWS_BASE, timeout=15.0, follow_redirects=True)
    if r.status_code != 200:
        return []
    out: dict[int, str] = {}
    for raw_href in re.findall(r'href=["\']([^"\']*/ar/news/\d+[^"\']*)["\']', r.text, re.I):
        full_u = normalize_ys_url(urljoin(YS_NEWS_BASE, raw_href))
        item_id = extract_ys_id(full_u)
        if item_id >= 10_000_000 and "download-yalla-shoot" not in full_u.lower():
            out.setdefault(item_id, full_u)
    return sorted(out.items(), key=lambda x: x[0], reverse=True)


def fetch_new_article_urls(
    client: httpx.Client,
    existing_urls: set[str],
    *,
    max_pages: int = 20,
    initial_limit: int = 10,
    max_articles: int = 0,
    log=None,
) -> list[str]:
    """Combine /ar/news HTML (hero slider) + get_news_more JSON pages to catch EVERY missing/new article."""
    emit = log or (lambda _msg: None)
    existing_ids = {extract_ys_id(u) for u in existing_urls if extract_ys_id(u)}
    is_cold_start = len(existing_ids) == 0
    found_map: dict[int, str] = {}

    # 1) Always scan /ar/news HTML first (Yalla Shoot hides Hero/Featured articles from get_news_more!)
    hero_items = _extract_html_hero_urls(client)
    hero_new = 0
    for item_id, full_u in hero_items:
        if item_id not in existing_ids and full_u not in existing_urls:
            found_map[item_id] = full_u
            hero_new += 1
    emit(f"  [SCAN] HTML /ar/news: {len(hero_items)} articles | missing_new={hero_new}")

    # 2) Walk chronological get_news_more JSON pages (with cache-busting)
    for page_num in range(1, max_pages + 1):
        r = client.get(f"{YS_NEWS_API}?page={page_num}", timeout=15.0, follow_redirects=True)
        if r.status_code != 200:
            emit(f"  [SCAN] Page {page_num}: HTTP {r.status_code} (stopped)")
            break
        try:
            items = r.json().get("items") or []
        except ValueError:
            break
        if not items:
            break

        page_new = 0
        hit_known = False
        first_id = int(items[0].get("id") or 0)
        for it in items:
            item_id = int(it.get("id") or 0)
            if item_id < 10_000_000:
                continue
            slug = str(it.get("slug") or "").strip("/")
            raw_link = str(it.get("link") or "").strip()
            full_u = normalize_ys_url(raw_link or f"{YS_NEWS_BASE}/{item_id}/{slug}")
            if item_id in existing_ids or full_u in existing_urls:
                if page_num >= 2:
                    hit_known = True
                    break
                continue
            if item_id not in found_map:
                found_map[item_id] = full_u
                page_new += 1

        emit(f"  [SCAN] Page {page_num}: {len(items)} items | top_id={first_id} | new={page_new} | caught_up={hit_known}")
        if hit_known or (page_num == 1 and page_new == 0) or is_cold_start:
            break

    # Return newest-first, applying cold-start or batch cap if set
    ordered = [u for _, u in sorted(found_map.items(), key=lambda x: x[0], reverse=True)]
    if is_cold_start and initial_limit > 0:
        return ordered[:initial_limit]
    if max_articles > 0:
        return ordered[:max_articles]
    return ordered


def fetch_and_parse_article(client: httpx.Client, url: str) -> dict[str, Any]:
    """Fetch a single Yalla Shoot article and extract full text, media, embeds, metadata & related entities."""
    r = client.get(url, timeout=15.0, follow_redirects=True)
    r.raise_for_status()
    html = r.text
    final_url = normalize_ys_url(str(r.url))

    metas: dict[str, str] = {}
    for m in re.finditer(r'<meta\s+[^>]*?(?:property|name)=["\']([^"\']+)["\'][^>]*?content=["\']([^"\']*)["\']', html, re.I):
        metas[m.group(1).strip()] = unescape(m.group(2).strip())
    for m in re.finditer(r'<meta\s+[^>]*?content=["\']([^"\']*)["\'][^>]*?(?:property|name)=["\']([^"\']+)["\']', html, re.I):
        metas.setdefault(m.group(2).strip(), unescape(m.group(1).strip()))

    json_lds: list[Any] = []
    for m in re.finditer(r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>([\s\S]*?)</script>', html, re.I):
        with suppress(Exception):
            json_lds.append(json.loads(m.group(1).strip()))

    h1_m = re.search(r"<h1[^>]*>([\s\S]*?)</h1>", html, re.I)
    title = _strip_tags(h1_m.group(1)) if h1_m else metas.get("og:title", "")

    # Narrow to main article block and split off the "أقسام الخبر" footer cleanly
    art_m = re.search(r"(<article[\s\S]*?</article>)", html, re.I)
    art_html = art_m.group(1) if art_m else html
    split_m = re.search(r"<h2[^>]*>\s*أقسام الخبر\s*</h2>", art_html, re.I)
    body_html = art_html[: split_m.start()] if split_m else art_html
    footer_html = art_html[split_m.start() :] if split_m else html

    inner_headings = [
        _strip_tags(m.group(2))
        for m in re.finditer(r"<(h2|h3)[^>]*>([\s\S]*?)</\1>", body_html, re.I)
        if _strip_tags(m.group(2)) and _strip_tags(m.group(2)) not in _SKIP_HEADINGS
    ]
    paragraphs = [
        _strip_tags(m.group(1))
        for m in re.finditer(r"<p[^>]*>([\s\S]*?)</p>", body_html, re.I)
        if len(_strip_tags(m.group(1))) >= 18
    ]

    main_image = metas.get("og:image") or metas.get("twitter:image") or ""
    inline_images = list(
        dict.fromkeys(
            urljoin(final_url, m.group(1))
            for m in re.finditer(r'<img[^>]+(?:data-src|src)=["\']([^"\']+)["\']', body_html, re.I)
            if not m.group(1).startswith("data:") and "/48/" not in m.group(1) and "/64/" not in m.group(1)
        )
    )
    embeds = list(
        dict.fromkeys(
            m.group(1)
            for m in re.finditer(r'<iframe[^>]+src=["\']([^"\']+(?:youtube|youtu\.be|twitter|x\.com|facebook|instagram)[^"\']*)["\']', body_html, re.I)
            if m.group(1)
        )
    )

    related: dict[str, list[dict[str, str]]] = {"leagues": [], "teams": [], "players": []}
    seen_ent: set[str] = set()
    for m in re.finditer(r'<a[^>]+href=["\']([^"\'#]+)["\'][^>]*>([\s\S]*?)</a>', footer_html, re.I):
        href = urljoin(final_url, m.group(1).strip())
        txt = _strip_tags(m.group(2))
        if not txt or href in seen_ent:
            continue
        seen_ent.add(href)
        slug_en = unquote(href.rstrip("/").split("/")[-1]).replace("-", " ")
        if "/championship/" in href:
            related["leagues"].append({"name": txt, "en": slug_en, "url": href})
        elif "/team/" in href:
            related["teams"].append({"name": txt, "en": slug_en, "url": href})
        elif "/player/" in href:
            related["players"].append({"name": txt, "en": slug_en, "url": href})

    pub_date = metas.get("article:published_time") or ""
    for ld in json_lds:
        items = ld if isinstance(ld, list) else [ld]
        for it in items:
            if isinstance(it, dict) and str(it.get("@type", "")).lower() in ("newsarticle", "article"):
                pub_date = pub_date or str(it.get("datePublished") or "")

    tags = [x["name"] for grp in related.values() for x in grp][:8]
    return {
        "source_url": final_url,
        "title": title,
        "subtitle_or_summary": metas.get("description") or metas.get("og:description") or "",
        "inner_headings": inner_headings,
        "published_at": pub_date,
        "paragraphs": paragraphs,
        "main_image": main_image,
        "inline_images": [img for img in inline_images if img != main_image][:6],
        "embeds": embeds[:4],
        "related_entities": related,
        "tags": tags,
    }
