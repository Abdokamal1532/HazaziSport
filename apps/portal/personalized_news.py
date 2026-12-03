"""Zero-Login Personalized 'For You' News Recommendation Engine (Favorites + Searches + Views)."""

from __future__ import annotations

from typing import Any

from django.db.models import Q
from django.http import HttpRequest
from django.utils import timezone

from apps.analytics.fan_models import FanActivity, FanFavorite, FanProfile, FanSearchLog
from apps.editorial.models import Article
from apps.portal.news_service import live_articles_q


def _entity_ids_and_names(art: Article) -> tuple[set[int], set[int], set[int], dict[str, dict[int, str]]]:
    l_map = {lg.pk: (lg.name_ar or lg.name) for lg in art.leagues.all()}
    if art.league_id and art.league:
        l_map.setdefault(art.league_id, art.league.name_ar or art.league.name)
    t_map = {tm.pk: (tm.name_ar or tm.name) for tm in art.teams.all()}
    if art.team_id and art.team:
        t_map.setdefault(art.team_id, art.team.name_ar or art.team.name)
    p_map = {pl.pk: (pl.name_ar or pl.name) for pl in art.players.all()}
    if art.player_id and art.player:
        p_map.setdefault(art.player_id, art.player.name_ar or art.player.name)
    return set(l_map), set(t_map), set(p_map), {"league": l_map, "team": t_map, "player": p_map}


def _collect_fan_signals(fan: FanProfile) -> dict[str, Any]:
    fav_teams, fav_leagues, fav_players = set(), set(), set()
    for fav in FanFavorite.objects.filter(fan=fan, is_active=True).only("kind", "object_id")[:40]:
        if not str(fav.object_id).isdigit():
            continue
        oid = int(fav.object_id)
        if fav.kind == FanFavorite.Kind.TEAM:
            fav_teams.add(oid)
        elif fav.kind == FanFavorite.Kind.LEAGUE:
            fav_leagues.add(oid)
        elif fav.kind == FanFavorite.Kind.PLAYER:
            fav_players.add(oid)
    if fan.favorite_team_id:
        fav_teams.add(int(fan.favorite_team_id))

    view_teams, view_leagues, view_players = set(), set(), set()
    for act in FanActivity.objects.filter(fan=fan, hidden_by_fan=False).only("kind", "object_id")[:30]:
        if not str(act.object_id).isdigit():
            continue
        oid = int(act.object_id)
        if act.kind == FanActivity.Kind.TEAM:
            view_teams.add(oid)
        elif act.kind == FanActivity.Kind.LEAGUE:
            view_leagues.add(oid)
        elif act.kind == FanActivity.Kind.PLAYER:
            view_players.add(oid)

    searches = [
        q.strip()
        for q in FanSearchLog.objects.filter(fan=fan, hidden_by_fan=False).values_list("query", flat=True)[:12]
        if q and len(q.strip()) >= 2
    ]
    return {
        "fav_teams": fav_teams, "fav_leagues": fav_leagues, "fav_players": fav_players,
        "view_teams": view_teams, "view_leagues": view_leagues, "view_players": view_players,
        "searches": list(dict.fromkeys(searches)),
    }


def _score_article(art: Article, sig: dict[str, Any]) -> tuple[int, str]:
    l_ids, t_ids, p_ids, names = _entity_ids_and_names(art)
    score = 0
    reason = ""

    # 1) Active Favorites (weight +5)
    for kind, ids_set, fav_set in (
        ("team", t_ids, sig["fav_teams"]),
        ("player", p_ids, sig["fav_players"]),
        ("league", l_ids, sig["fav_leagues"]),
    ):
        hit = ids_set & fav_set
        if hit:
            score += 5 * len(hit)
            if not reason:
                first_id = next(iter(hit))
                reason = f"لأنك تتابع {names[kind].get(first_id, '')}".strip()

    # 2) Recent Searches (weight +3)
    searchable = f"{art.title} {art.tags} {' '.join(names['team'].values())} {' '.join(names['player'].values())} {' '.join(names['league'].values())}".lower()
    for q in sig["searches"]:
        if q.lower() in searchable:
            score += 3
            if not reason:
                reason = f"من اهتمامات بحثك: {q[:28]}"
            break

    # 3) Viewing History (weight +2)
    for kind, ids_set, view_set in (
        ("team", t_ids, sig["view_teams"]),
        ("player", p_ids, sig["view_players"]),
        ("league", l_ids, sig["view_leagues"]),
    ):
        hit = ids_set & view_set
        if hit:
            score += 2 * len(hit)
            if not reason:
                first_id = next(iter(hit))
                reason = f"مرتبط بتصفحك: {names[kind].get(first_id, '')}".strip()

    return score, reason


def get_personalized_for_you_news(request: HttpRequest, *, limit: int = 4) -> dict[str, Any]:
    """Return 4 personalized 'For You' articles based on fan favorites, searches & views (or top trending fallback)."""
    now = timezone.now()
    candidates = list(
        Article.objects.filter(live_articles_q(now))
        .filter(Q(expires_at__isnull=True) | Q(expires_at__gte=now))
        .select_related("league", "team", "player", "cover_media")
        .prefetch_related("leagues", "teams", "players")
        .order_by("-published_at", "-created_at")[:32]
    )
    if not candidates:
        return {"for_you_articles": [], "for_you_personalized": False}

    vid = (request.COOKIES.get("hz_vid") or "").strip()[:64]
    fan = FanProfile.objects.filter(fan_uuid=vid).first() if vid else None
    signals = _collect_fan_signals(fan) if fan else None

    has_signals = bool(
        signals
        and (
            signals["fav_teams"] or signals["fav_leagues"] or signals["fav_players"]
            or signals["view_teams"] or signals["view_leagues"] or signals["view_players"]
            or signals["searches"]
        )
    )

    if has_signals and signals is not None:
        scored = []
        for idx, art in enumerate(candidates):
            sc, reason = _score_article(art, signals)
            scored.append((sc, art.views_count, -idx, art, reason))
        scored.sort(key=lambda x: (x[0], x[1], x[2]), reverse=True)
        matched_any = any(x[0] > 0 for x in scored[:limit])
        items = [
            {
                "article": art,
                "reason": reason if sc > 0 else "الأكثر تفاعلاً الآن",
                "is_personalized": sc > 0,
            }
            for sc, _v, _i, art, reason in scored[:limit]
        ]
        return {"for_you_articles": items, "for_you_personalized": matched_any}

    # Cold-start visitor: show most viewed / freshest articles
    trending = sorted(candidates, key=lambda a: (a.views_count, a.published_at or a.created_at), reverse=True)[:limit]
    return {
        "for_you_articles": [
            {"article": art, "reason": "الأكثر قراءة الآن", "is_personalized": False}
            for art in trending
        ],
        "for_you_personalized": False,
    }
