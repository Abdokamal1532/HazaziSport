"""Automated Yalla Shoot -> Gemini 3.8 Flash Exclusive Rewriter -> Hazazi Sport Neon Publisher."""

from __future__ import annotations

import json
import os
import re
from contextlib import suppress
from datetime import datetime
from typing import Any

import httpx
from django.core.cache import cache
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from apps.editorial.models import Article
from apps.editorial.news_entity_matcher import match_sports_entities
from apps.editorial.news_media import store_news_image_in_db
from apps.editorial.news_scraper import (
    YS_HEADERS,
    fetch_and_parse_article,
    fetch_new_article_urls,
    normalize_ys_url,
)

_BRAND_RE = re.compile(r"(يلا\s*شووت|يلا\s*شوت|يلاشووت|يلاشوت|yalla\s*shoot|ysscores)", re.I)
_VALID_CATS = {c[0] for c in Article.CategoryChoices.choices}


def scrub_brand(text: str) -> str:
    return _BRAND_RE.sub("هزازي سبورت", (text or "").strip())


def rewrite_article_gemini(raw: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
    """Rewrite article exclusively via Gemini 3.8 Flash for SEO uniqueness with strict journalistic rules."""
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None, "GEMINI_API_KEY missing"

    prompt = (
        "أنت رئيس تحرير رياضي محترف في موقع «هزازي سبورت».\n"
        "أعد صياغة الخبر الرياضي التالي بالكامل بأسلوب صحفي عربي احترافي حصري وقوي لمحركات البحث (SEO)، مع الالتزام الصارم بجميع القواعد:\n"
        "1. أعد صياغة العنوان الرئيسي (title) والملخص (subtitle_or_summary) وكل فقرة في (paragraphs) بجمل وتراكيب ومفردات جديدة تماماً (ممنوع النسخ الحرفي لأي فقرة).\n"
        "2. حافظ على 100% من الحقائق والأسماء والأرقام والتواريخ والأندية والبطولات والتصريحات بدقة متناهية بدون أي نقص أو تحريف أو اختراع.\n"
        "3. ممنوع تماماً اختراع أو إضافة عبارات غير موجودة في الخبر مثل «في تصريحات خاصة لموقعنا» أو «صرح لهزازي سبورت» — انسب التصريحات لمصدرها الأصلي بدقة وموضوعية.\n"
        "4. احذف أي ذكر لموقع «يلا شووت» أو «يلا شوت» أو «YSscores» أو اسم الكاتب الأصلي، واجعل العنوان الوصفي للـ SEO ينتهي بـ «| هزازي سبورت».\n"
        "5. اختر التصنيف الأنسب من القائمة فقط: breaking, transfers, tactics, match_report, statements, special.\n"
        "6. أرجع JSON صالح فقط بالمفاتيح: title, subtitle_or_summary, paragraphs (array of strings), meta_title, meta_description, category.\n\n"
        f"الخبر الأصلي:\n{json.dumps({'title': raw['title'], 'subtitle_or_summary': raw['subtitle_or_summary'], 'paragraphs': raw['paragraphs']}, ensure_ascii=False)}"
    )

    last_err = ""
    for model in ("gemini-3.8-flash", "gemini-3.5-flash-lite"):
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
            r = httpx.post(
                url,
                params={"key": api_key},
                json={
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {"temperature": 0.72, "responseMimeType": "application/json"},
                },
                timeout=40.0,
            )
            if r.status_code == 200:
                txt = r.json()["candidates"][0]["content"]["parts"][0]["text"]
                parsed = json.loads(txt)
                if parsed.get("title") and parsed.get("paragraphs"):
                    parsed["_model"] = model
                    return parsed, ""
            last_err = f"{model}: HTTP {r.status_code}"
        except Exception as exc:
            last_err = f"{model}: {exc}"
    return None, last_err


def _build_blocks(paragraphs: list[str], headings: list[str], images: list[str], embeds: list[str]) -> list[dict[str, Any]]:
    blocks: list[dict[str, Any]] = []
    for idx, p in enumerate(paragraphs):
        if idx == 1 and headings:
            blocks.append({"type": "heading", "text": scrub_brand(headings[0])})
        blocks.append({"type": "paragraph", "text": scrub_brand(p)})
        if idx == 1 and images:
            blocks.append({"type": "image", "url": images[0], "caption": ""})
    for emb in embeds:
        blocks.append({"type": "embed", "url": emb})
    return blocks


def sync_yallashoot_news(
    *,
    max_articles: int = 0,
    initial_limit: int = 5,
    max_pages: int = 12,
    log=None,
) -> dict[str, Any]:
    """Fetch ALL new articles from Yalla Shoot since our last source_url, rewrite via Gemini 3.8 Flash & publish."""
    emit = log or (lambda msg: None)
    existing = {
        normalize_ys_url(u)
        for u in Article.objects.exclude(source_url__isnull=True).exclude(source_url="").values_list("source_url", flat=True)
    }

    stats: dict[str, Any] = {"found": 0, "published": 0, "drafts": 0, "errors": 0, "items": []}
    with httpx.Client(headers=YS_HEADERS) as client:
        urls = fetch_new_article_urls(
            client,
            existing,
            max_pages=max_pages,
            initial_limit=initial_limit,
            max_articles=max_articles,
            log=emit,
        )
        stats["found"] = len(urls)
        emit(f"[NEWS SYNC] Found {len(urls)} new article(s) on Yalla Shoot.")

        # Process oldest-first so newest ends up on top of the homepage
        for idx, url in enumerate(reversed(urls), start=1):
            if Article.objects.filter(source_url=url).exists():
                continue
            try:
                raw = fetch_and_parse_article(client, url)
                if not raw.get("title") or not raw.get("paragraphs"):
                    continue

                rewritten, g_err = rewrite_article_gemini(raw)
                leagues, teams, players = match_sports_entities(raw.get("related_entities") or {})
                pub_dt = parse_datetime(raw.get("published_at") or "") if raw.get("published_at") else None
                if pub_dt and timezone.is_naive(pub_dt):
                    pub_dt = timezone.make_aware(pub_dt)
                pub_dt = pub_dt or timezone.now()

                if rewritten:
                    title = scrub_brand(rewritten["title"])[:220]
                    excerpt = scrub_brand(rewritten.get("subtitle_or_summary") or "")[:360]
                    paras = [scrub_brand(p) for p in rewritten["paragraphs"] if str(p).strip()]
                    meta_title = scrub_brand(rewritten.get("meta_title") or f"{title} | هزازي سبورت")[:160]
                    meta_desc = scrub_brand(rewritten.get("meta_description") or excerpt)[:260]
                    cat = rewritten.get("category") if rewritten.get("category") in _VALID_CATS else Article.CategoryChoices.MATCH_REPORT
                    status = Article.StatusChoices.PUBLISHED
                    model_used = rewritten.get("_model", "gemini")
                else:
                    # Safety Fallback: NEVER auto-publish unrewritten text — save strictly as DRAFT!
                    title = scrub_brand(raw["title"])[:220]
                    excerpt = scrub_brand(raw.get("subtitle_or_summary") or "")[:360]
                    paras = [scrub_brand(p) for p in raw["paragraphs"]]
                    meta_title = f"{title} | هزازي سبورت"[:160]
                    meta_desc = excerpt[:260]
                    cat = Article.CategoryChoices.MATCH_REPORT
                    status = Article.StatusChoices.DRAFT
                    model_used = f"DRAFT_FALLBACK ({g_err})"

                tags_str = ", ".join(raw.get("tags") or [])[:260]
                cover_asset = store_news_image_in_db(
                    client, raw.get("main_image") or "", title=title, tags=tags_str
                )
                stored_inlines: list[str] = []
                for inl_url in raw.get("inline_images") or []:
                    inl_asset = store_news_image_in_db(client, inl_url, title=title, tags=tags_str)
                    if inl_asset and inl_asset.file:
                        stored_inlines.append(inl_asset.file.url)

                blocks = _build_blocks(paras, raw.get("inner_headings") or [], stored_inlines, raw.get("embeds") or [])
                art = Article.objects.create(
                    title=title,
                    excerpt=excerpt,
                    blocks=blocks,
                    category=cat,
                    status=status,
                    tags=tags_str,
                    published_at=pub_dt if isinstance(pub_dt, datetime) else timezone.now(),
                    cover_media=cover_asset,
                    cover_image_url="" if cover_asset else (raw.get("main_image") or "")[:500],
                    image_alt=title[:220],
                    image_credit="هزازي سبورت",
                    author_name="هزازي سبورت",
                    source_url=url,
                    league=leagues[0] if leagues else None,
                    team=teams[0] if teams else None,
                    player=players[0] if players else None,
                    meta_title=meta_title,
                    meta_description=meta_desc,
                )
                if leagues:
                    art.leagues.set(leagues)
                if teams:
                    art.teams.set(teams)
                if players:
                    art.players.set(players)
                if status == Article.StatusChoices.PUBLISHED:
                    stats["published"] += 1
                else:
                    stats["drafts"] += 1
                stats["items"].append({"id": art.pk, "title": art.title, "status": art.status, "model": model_used, "url": f"/news/{art.slug}/"})
                emit(f"  [{idx}/{len(urls)}] {art.status.upper()} ({model_used}): {art.title}")
            except Exception as exc:
                stats["errors"] += 1
                emit(f"  [{idx}/{len(urls)}] ERROR on {url}: {exc}")

    if stats["published"] > 0:
        with suppress(Exception):
            cache.delete("portal:home_v3")
            cache.delete("portal:breaking_news_v1")
    return stats
