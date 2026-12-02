"""Zero-Login Fan Profile Portal View & Hybrid Identity / Sync / Soft-Delete REST APIs."""

from __future__ import annotations

import json
import uuid
from contextlib import suppress
from typing import Any

from django.http import HttpRequest, JsonResponse
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from django.views.generic import TemplateView

from apps.analytics.fan_models import FanActivity, FanFavorite, FanProfile, FanSearchLog
from apps.analytics.geo import country_display_name, enrich_ip_intel
from apps.analytics.middleware import get_client_ip
from apps.analytics.services.fan_service import build_fan_stats, build_for_you_feed
from apps.editorial.models import Article
from apps.leagues.models import League
from apps.matches.models import Match
from apps.players.models import Player
from apps.teams.models import Team


def _get_or_init_fan(request: HttpRequest, fallback_uuid: str = "") -> tuple[FanProfile, bool]:
    """Resolve FanProfile from hz_vid cookie or localStorage fallback UUID (auto-healing)."""
    vid = (request.COOKIES.get("hz_vid") or fallback_uuid or "").strip()[:64]
    created_cookie = False
    if not vid:
        vid = uuid.uuid4().hex[:32]
        created_cookie = True
    elif not request.COOKIES.get("hz_vid"):
        created_cookie = True

    fan = FanProfile.objects.filter(fan_uuid=vid).first()
    if fan is None:
        ip = get_client_ip(request)
        intel = enrich_ip_intel(ip)
        cc = (request.META.get("HTTP_X_VERCEL_IP_COUNTRY") or (intel.country_code if intel else "") or "").upper()[:10]
        fan = FanProfile.objects.create(
            fan_uuid=vid,
            country_code=cc,
            country_name=country_display_name(cc),
            region=(request.META.get("HTTP_X_VERCEL_IP_COUNTRY_REGION") or (intel.region if intel else ""))[:120],
            city=(request.META.get("HTTP_X_VERCEL_IP_CITY") or (intel.city if intel else ""))[:120],
            timezone_name=(intel.timezone_name if intel else "")[:80],
            isp=(intel.isp if intel else "")[:200],
            last_ip=ip,
            known_ips=[ip],
        )
    return fan, created_cookie


def _resolve_fav_meta(kind: str, obj_id: str) -> tuple[str, str]:
    """Resolve readable Arabic title & portal URL for a favorited entity."""
    if kind == FanFavorite.Kind.TEAM and obj_id.isdigit():
        t = Team.objects.filter(pk=int(obj_id)).only("id", "name", "name_ar").first()
        if t:
            return (t.name_ar or t.name), reverse("portal:team_detail", args=[t.pk])
    elif kind == FanFavorite.Kind.LEAGUE and obj_id.isdigit():
        lg = League.objects.filter(pk=int(obj_id)).only("id", "name", "name_ar", "slug").first()
        if lg:
            return (lg.name_ar or lg.name), reverse("portal:league_detail", args=[lg.slug])
    elif kind == FanFavorite.Kind.MATCH and obj_id.isdigit():
        m = Match.objects.filter(pk=int(obj_id)).select_related("home_team", "away_team").only(
            "id", "home_team__name", "home_team__name_ar", "away_team__name", "away_team__name_ar",
        ).first()
        if m:
            return f"{m.home_team.name_ar or m.home_team.name} × {m.away_team.name_ar or m.away_team.name}", reverse("portal:match_detail", args=[m.pk])
    elif kind == FanFavorite.Kind.PLAYER and obj_id.isdigit():
        pl = Player.objects.filter(pk=int(obj_id)).only("id", "name", "name_ar").first()
        if pl:
            return (pl.name_ar or pl.name), reverse("portal:player_detail", args=[pl.pk])
    elif kind == FanFavorite.Kind.ARTICLE and obj_id:
        a = Article.objects.filter(slug=obj_id).only("id", "title", "slug").first()
        if a:
            return a.title[:220], reverse("portal:article_detail", args=[a.slug])
    return obj_id[:120], "/"


class PortalFanProfileView(TemplateView):
    """Rich Zero-Login Fan Profile page: Identity, Geo, Favorites, Timeline, Searches, For You & Sync Code."""

    template_name = "portal/fan_profile.html"

    def get(self, request: HttpRequest, *args: Any, **kwargs: Any):
        self.fan, self._set_cookie = _get_or_init_fan(request)
        resp = super().get(request, *args, **kwargs)
        if self._set_cookie:
            resp.set_cookie("hz_vid", self.fan.fan_uuid, max_age=365 * 86400, samesite="Lax", httponly=False)
        return resp

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        ctx = super().get_context_data(**kwargs)
        fan = self.fan
        favs = list(FanFavorite.objects.filter(fan=fan, is_active=True))
        fav_team_obj = Team.objects.filter(pk=fan.favorite_team_id).only("id", "name", "name_ar", "logo_url").first() if fan.favorite_team_id else None
        ctx.update({
            "fan": fan,
            "fan_stats": build_fan_stats(fan),
            "for_you": build_for_you_feed(fan),
            "fav_team_obj": fav_team_obj,
            "fav_teams": [f for f in favs if f.kind == FanFavorite.Kind.TEAM],
            "fav_leagues": [f for f in favs if f.kind == FanFavorite.Kind.LEAGUE],
            "fav_matches": [f for f in favs if f.kind == FanFavorite.Kind.MATCH],
            "fav_players": [f for f in favs if f.kind == FanFavorite.Kind.PLAYER],
            "fav_articles": [f for f in favs if f.kind == FanFavorite.Kind.ARTICLE],
            "activities": list(FanActivity.objects.filter(fan=fan, hidden_by_fan=False)[:60]),
            "searches": list(FanSearchLog.objects.filter(fan=fan, hidden_by_fan=False)[:30]),
            "popular_teams": list(Team.objects.exclude(logo_url="").only("id", "name", "name_ar", "logo_url")[:24]),
        })
        return ctx


def _json_body(request: HttpRequest) -> dict[str, Any]:
    with suppress(Exception):
        return json.loads((request.body or b"{}").decode("utf-8"))
    return {}


@csrf_exempt
@require_POST
def fan_sync_identity_api(request: HttpRequest) -> JsonResponse:
    """Auto-heal cookie from localStorage UUID and mirror existing localStorage favorites to server."""
    body = _json_body(request)
    fan, set_ck = _get_or_init_fan(request, fallback_uuid=str(body.get("fan_uuid") or ""))
    local_favs = body.get("favorites") or {}
    kind_map = {"teams": FanFavorite.Kind.TEAM, "leagues": FanFavorite.Kind.LEAGUE, "matches": FanFavorite.Kind.MATCH, "players": FanFavorite.Kind.PLAYER}
    for key, kind in kind_map.items():
        for raw_id in (local_favs.get(key) or [])[:30]:
            oid = str(raw_id).strip()[:120]
            if oid and not FanFavorite.objects.filter(fan=fan, kind=kind, object_id=oid).exists():
                title, url = _resolve_fav_meta(kind, oid)
                FanFavorite.objects.create(fan=fan, kind=kind, object_id=oid, title=title, url=url, is_active=True)

    active = list(FanFavorite.objects.filter(fan=fan, is_active=True).values("kind", "object_id"))
    grouped: dict[str, list[str]] = {"teams": [], "leagues": [], "matches": [], "players": [], "articles": []}
    rev_map = {"team": "teams", "league": "leagues", "match": "matches", "player": "players", "article": "articles"}
    for row in active:
        grouped[rev_map.get(row["kind"], "teams")].append(row["object_id"])

    resp = JsonResponse({
        "ok": True, "fan_uuid": fan.fan_uuid, "sync_code": fan.sync_code,
        "display_name": fan.display_name, "favorites": grouped,
    })
    if set_ck:
        resp.set_cookie("hz_vid", fan.fan_uuid, max_age=365 * 86400, samesite="Lax", httponly=False)
    return resp


@csrf_exempt
@require_POST
def fan_favorite_toggle_api(request: HttpRequest) -> JsonResponse:
    """Toggle a server-synced favorite (soft-removes on unfavorite so Admin keeps full history)."""
    body = _json_body(request)
    fan, set_ck = _get_or_init_fan(request, fallback_uuid=str(body.get("fan_uuid") or ""))
    kind_raw = str(body.get("kind") or "").strip().lower()
    kind_norm = {"teams": "team", "leagues": "league", "matches": "match", "players": "player", "articles": "article"}.get(kind_raw, kind_raw)
    if kind_norm not in FanFavorite.Kind.values:
        return JsonResponse({"ok": False, "error": "Invalid kind"}, status=400)
    oid = str(body.get("object_id") or "").strip()[:120]
    if not oid:
        return JsonResponse({"ok": False, "error": "Missing object_id"}, status=400)

    existing = FanFavorite.objects.filter(fan=fan, kind=kind_norm, object_id=oid).first()
    now = timezone.now()
    if existing:
        existing.is_active = not existing.is_active
        existing.removed_at = None if existing.is_active else now
        existing.save(update_fields=["is_active", "removed_at"])
        added = existing.is_active
    else:
        title, url = _resolve_fav_meta(kind_norm, oid)
        FanFavorite.objects.create(fan=fan, kind=kind_norm, object_id=oid, title=title, url=url, is_active=True)
        added = True

    resp = JsonResponse({"ok": True, "added": added, "fan_uuid": fan.fan_uuid})
    if set_ck:
        resp.set_cookie("hz_vid", fan.fan_uuid, max_age=365 * 86400, samesite="Lax", httponly=False)
    return resp


@csrf_exempt
@require_POST
def fan_history_delete_api(request: HttpRequest) -> JsonResponse:
    """Soft-delete browsing history or searches from fan view ONLY — permanently preserved for Admin."""
    body = _json_body(request)
    fan, _ = _get_or_init_fan(request)
    now = timezone.now()
    action = str(body.get("action") or "")
    if action == "clear_activities":
        FanActivity.objects.filter(fan=fan, hidden_by_fan=False).update(hidden_by_fan=True, hidden_at=now)
    elif action == "delete_activity" and str(body.get("id") or "").isdigit():
        FanActivity.objects.filter(fan=fan, pk=int(body["id"])).update(hidden_by_fan=True, hidden_at=now)
    elif action == "clear_searches":
        FanSearchLog.objects.filter(fan=fan, hidden_by_fan=False).update(hidden_by_fan=True, hidden_at=now)
    elif action == "delete_search" and str(body.get("id") or "").isdigit():
        FanSearchLog.objects.filter(fan=fan, pk=int(body["id"])).update(hidden_by_fan=True, hidden_at=now)
    else:
        return JsonResponse({"ok": False, "error": "Invalid action"}, status=400)
    return JsonResponse({"ok": True})


@csrf_exempt
@require_POST
def fan_update_profile_api(request: HttpRequest) -> JsonResponse:
    """Update optional nickname, avatar team crest, and personal preferences."""
    body = _json_body(request)
    fan, _ = _get_or_init_fan(request)
    if "nickname" in body:
        fan.nickname = str(body.get("nickname") or "").strip()[:60]
    if "favorite_team_id" in body:
        raw_tid = str(body.get("favorite_team_id") or "").strip()
        fan.favorite_team_id = int(raw_tid) if raw_tid.isdigit() else None
    if isinstance(body.get("preferences"), dict):
        prefs = dict(fan.preferences or {})
        prefs.update({k: v for k, v in body["preferences"].items() if k in ("theme", "time_format", "goal_sound")})
        fan.preferences = prefs
    fan.save(update_fields=["nickname", "favorite_team_id", "preferences"])
    return JsonResponse({"ok": True, "display_name": fan.display_name})


@csrf_exempt
@require_POST
def fan_link_sync_code_api(request: HttpRequest) -> JsonResponse:
    """Transfer an existing FanProfile to another device using its 8-char sync_code (zero login)."""
    body = _json_body(request)
    code = str(body.get("sync_code") or "").strip().upper()
    target = FanProfile.objects.filter(sync_code=code).first()
    if not target:
        return JsonResponse({"ok": False, "error": "كود المزامنة غير صحيح أو غير موجود."}, status=404)
    resp = JsonResponse({"ok": True, "fan_uuid": target.fan_uuid, "display_name": target.display_name})
    resp.set_cookie("hz_vid", target.fan_uuid, max_age=365 * 86400, samesite="Lax", httponly=False)
    return resp
