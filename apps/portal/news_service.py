"""Cached data loaders for Phase 6 News Center & Phase 7 Article Detail."""

import re
from typing import Any
from urllib.parse import unquote

from django.core.cache import cache
from django.core.paginator import Paginator
from django.db.models import F, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone

from apps.editorial.models import Article


def live_articles_q(now=None) -> Q:
    """Published articles show immediately; Scheduled articles go live once published_at <= now."""
    now = now or timezone.now()
    return Q(status=Article.StatusChoices.PUBLISHED) | Q(
        status=Article.StatusChoices.SCHEDULED, published_at__isnull=False, published_at__lte=now
    )


def get_news_list_data(*, category: str = "", q: str = "", tag: str = "", page: int = 1) -> dict[str, Any]:
    """Load paginated public News Center with category/search/tag filters & Most Read sidebar."""
    now = timezone.now()
    qs = (
        Article.objects.filter(live_articles_q(now))
        .filter(Q(expires_at__isnull=True) | Q(expires_at__gte=now))
        .select_related("league", "cover_media")
        .only(
            "id", "title", "subtitle", "slug", "excerpt", "category", "tags",
            "published_at", "is_breaking", "is_pinned", "views_count", "reading_time_minutes",
            "cover_image", "cover_image_url", "cover_media__id", "cover_media__file",
            "league__id", "league__name", "league__name_ar", "league__slug",
        )
    )
    if category:
        qs = qs.filter(category=category)
    if tag:
        qs = qs.filter(tags__icontains=tag)
    if q:
        qs = qs.filter(Q(title__icontains=q) | Q(subtitle__icontains=q) | Q(excerpt__icontains=q) | Q(tags__icontains=q))

    paginator = Paginator(qs.order_by("-is_pinned", "pin_order", "-published_at", "-created_at"), 12)
    page_obj = paginator.get_page(page)

    top_articles = cache.get("portal:top_news_v1")
    if top_articles is None:
        top_articles = list(
            Article.objects.filter(live_articles_q(now))
            .only("id", "title", "slug", "views_count", "reading_time_minutes", "category")
            .order_by("-views_count", "-published_at")[:6]
        )
        cache.set("portal:top_news_v1", top_articles, 60)

    return {
        "page_obj": page_obj,
        "articles": list(page_obj.object_list),
        "categories": Article.CategoryChoices.choices,
        "active_category": category,
        "active_tag": tag,
        "search_q": q,
        "top_articles": top_articles,
    }


def _youtube_embed_url(url: str) -> str:
    m = re.search(
        r"(?:youtube\.com/(?:watch\?v=|embed/|shorts/|live/)|youtu\.be/)([A-Za-z0-9_-]{11})",
        url or "",
    )
    return f"https://www.youtube.com/embed/{m.group(1)}" if m else ""


def get_article_detail_data(slug: str) -> dict[str, Any]:
    """Load full Article Detail with blocks, gallery, entity links, SEO & related articles."""
    while "%" in slug:
        decoded = unquote(slug)
        if decoded == slug:
            break
        slug = decoded
    now = timezone.now()
    article = get_object_or_404(
        Article.objects.filter(live_articles_q(now))
        .select_related(
            "created_by", "cover_media", "league", "team", "player", "match__home_team", "match__away_team"
        )
        .prefetch_related("leagues", "teams", "players", "matches__home_team", "matches__away_team"),
        slug=slug,
    )
    Article.objects.filter(pk=article.pk).update(views_count=F("views_count") + 1)
    article.views_count += 1

    raw_blocks = article.blocks or []
    if not raw_blocks and article.body:
        raw_blocks = [{"type": "paragraph", "text": p.strip()} for p in article.body.split("\n\n") if p.strip()]
    blocks = []
    for blk in raw_blocks:
        if not isinstance(blk, dict):
            continue
        item = dict(blk)
        if item.get("type") == "embed":
            item["yt_embed"] = _youtube_embed_url(item.get("url", ""))
        blocks.append(item)

    def _merge(m2m_items, primary_obj):
        out = list(m2m_items)
        if primary_obj and all(o.pk != primary_obj.pk for o in out):
            out.insert(0, primary_obj)
        return out

    linked_leagues = _merge(article.leagues.all(), article.league)
    linked_teams = _merge(article.teams.all(), article.team)
    linked_players = _merge(article.players.all(), article.player)
    linked_matches = _merge(article.matches.all(), article.match)
    league_ids = [lg.pk for lg in linked_leagues]

    tags = [t.strip() for t in (article.tags or "").split(",") if t.strip()]
    related_q = Q(category=article.category)
    if league_ids:
        related_q |= Q(league_id__in=league_ids) | Q(leagues__id__in=league_ids)
    related = list(
        Article.objects.filter(live_articles_q(now))
        .exclude(pk=article.pk)
        .filter(related_q)
        .select_related("cover_media")
        .only("id", "title", "slug", "excerpt", "category", "reading_time_minutes", "views_count", "cover_image", "cover_image_url", "cover_media__file")
        .distinct()
        .order_by("-published_at", "-created_at")[:4]
    )

    return {
        "article": article,
        "blocks": blocks,
        "gallery": article.gallery or [],
        "tags": tags,
        "linked_leagues": linked_leagues,
        "linked_teams": linked_teams,
        "linked_players": linked_players,
        "linked_matches": linked_matches,
        "related_articles": related,
    }
