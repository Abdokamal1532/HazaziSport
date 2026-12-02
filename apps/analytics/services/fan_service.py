"""Hybrid Zero-Login Fan Identity, Activity Resolution, and Personalized 'For You' Service."""

from __future__ import annotations

from contextlib import suppress
from datetime import timedelta
from typing import Any
from urllib.parse import unquote

from django.db.models import Count, F, Q
from django.urls import reverse
from django.utils import timezone

from apps.analytics.fan_models import FanActivity, FanFavorite, FanProfile, FanSearchLog
from apps.analytics.geo import country_code_to_flag, country_display_name
from apps.editorial.models import Article
from apps.leagues.models import League
from apps.matches.models import Match
from apps.players.models import Player
from apps.teams.models import Team

_PAGE_TO_ACT = {
    "match_detail": FanActivity.Kind.MATCH,
    "article_detail": FanActivity.Kind.ARTICLE,
    "team_detail": FanActivity.Kind.TEAM,
    "player_detail": FanActivity.Kind.PLAYER,
    "league_detail": FanActivity.Kind.LEAGUE,
}


def resolve_activity_meta(page_type: str, slug: str, path: str) -> tuple[str, str, str]:
    """Return (kind, object_id, readable_arabic_title) for a visited portal URL."""
    kind = _PAGE_TO_ACT.get(page_type, FanActivity.Kind.PAGE)
    clean_slug = unquote(slug or "").strip()
    if kind == FanActivity.Kind.MATCH and clean_slug.isdigit():
        m = Match.objects.filter(pk=int(clean_slug)).select_related("home_team", "away_team").only(
            "id", "home_team__name", "home_team__name_ar", "away_team__name", "away_team__name_ar",
        ).first()
        if m:
            return kind, clean_slug, f"{m.home_team.name_ar or m.home_team.name} × {m.away_team.name_ar or m.away_team.name}"
    elif kind == FanActivity.Kind.ARTICLE and clean_slug:
        a = Article.objects.filter(slug=clean_slug).only("id", "title").first()
        if a:
            return kind, clean_slug, a.title[:240]
    elif kind == FanActivity.Kind.TEAM and clean_slug.isdigit():
        t = Team.objects.filter(pk=int(clean_slug)).only("id", "name", "name_ar").first()
        if t:
            return kind, clean_slug, t.name_ar or t.name
    elif kind == FanActivity.Kind.PLAYER and clean_slug.isdigit():
        pl = Player.objects.filter(pk=int(clean_slug)).only("id", "name", "name_ar").first()
        if pl:
            return kind, clean_slug, pl.name_ar or pl.name
    elif kind == FanActivity.Kind.LEAGUE and clean_slug:
        lg = League.objects.filter(slug=clean_slug).only("id", "name", "name_ar").first()
        if lg:
            return kind, clean_slug, lg.name_ar or lg.name
    labels = {
        "home": "الصفحة الرئيسية", "matches": "جدول المباريات", "competitions": "البطولات والمسابقات",
        "news_list": "الأخبار الرياضية", "search": "البحث الشامل", "favorites": "المفضلة",
    }
    return kind, clean_slug[:120], labels.get(page_type, unquote(path or "/")[:180])


def record_fan_visit(vid: str, session, page_type: str, slug: str, path: str, search_q: str = "") -> None:
    """Upsert FanProfile from cookie UUID, track IPs/devices, and log timestamped FanActivity & Search."""
    if not vid or getattr(session, "device_type", "") == "bot":
        return
    now = timezone.now()
    ip_intel = getattr(session, "ip_intel", None)
    cc = session.country_code or (ip_intel.country_code if ip_intel else "")
    region = session.region or (ip_intel.region if ip_intel else "")
    city = session.city or (ip_intel.city if ip_intel else "")
    tz_name = ip_intel.timezone_name if ip_intel else ""
    isp = ip_intel.isp if ip_intel else ""
    dev_sig = f"{session.device_type or 'desktop'} · {session.browser or 'Browser'} · {session.os or 'OS'}"

    fan, created = FanProfile.objects.get_or_create(
        fan_uuid=vid,
        defaults={
            "country_code": cc, "country_name": country_display_name(cc),
            "region": region, "city": city, "timezone_name": tz_name, "isp": isp,
            "last_ip": session.ip_address, "known_ips": [session.ip_address] if session.ip_address else [],
            "device_type": session.device_type, "browser": session.browser, "os": session.os,
            "known_devices": [dev_sig], "first_seen": now, "last_seen": now,
        },
    )
    if not created:
        ips = list(fan.known_ips or [])
        if session.ip_address and session.ip_address not in ips:
            ips.append(session.ip_address)
        devs = list(fan.known_devices or [])
        if dev_sig not in devs:
            devs.append(dev_sig)
        new_visit = 1 if (now - fan.last_seen) > timedelta(minutes=30) else 0
        fan.total_visits += new_visit
        fan.total_page_views += 1
        fan.last_seen = now
        if session.ip_address:
            fan.last_ip = session.ip_address
        fan.known_ips = ips[-20:]
        fan.known_devices = devs[-10:]
        if cc:
            fan.country_code, fan.country_name = cc, country_display_name(cc)
        if region:
            fan.region = region
        if city:
            fan.city = city
        if tz_name:
            fan.timezone_name = tz_name
        if isp:
            fan.isp = isp
        fan.device_type, fan.browser, fan.os = session.device_type, session.browser, session.os
        fan.fan_tier = fan.compute_tier()
        fan.save(update_fields=[
            "total_visits", "total_page_views", "last_seen", "last_ip", "known_ips", "known_devices",
            "country_code", "country_name", "region", "city", "timezone_name", "isp",
            "device_type", "browser", "os", "fan_tier",
        ])

    # Log meaningful content views (skip /profile/ itself to keep timeline clean)
    clean_path = unquote(path or "/")[:500]
    if clean_path.startswith("/profile"):
        return
    if page_type == "search" and search_q.strip():
        q_clean = search_q.strip()[:200]
        recent_q = FanSearchLog.objects.filter(fan=fan, query=q_clean, searched_at__gte=now - timedelta(minutes=2)).exists()
        if not recent_q:
            FanSearchLog.objects.create(fan=fan, query=q_clean, searched_at=now)
        return

    if page_type in _PAGE_TO_ACT:
        kind, obj_id, title = resolve_activity_meta(page_type, slug, clean_path)
        recent = FanActivity.objects.filter(fan=fan, url=clean_path, visited_at__gte=now - timedelta(minutes=2)).first()
        if recent:
            FanActivity.objects.filter(pk=recent.pk).update(visited_at=now, hidden_by_fan=False, hidden_at=None)
        else:
            FanActivity.objects.create(
                fan=fan, kind=kind, object_id=obj_id, title=title, url=clean_path,
                ip_address=session.ip_address, visited_at=now,
            )


def add_fan_stay_time(vid: str, path: str, seconds: int) -> None:
    """Attribute stay-time beacon seconds to FanProfile and latest matching FanActivity."""
    if not vid or seconds <= 0:
        return
    with suppress(Exception):
        fan = FanProfile.objects.filter(fan_uuid=vid).first()
        if not fan:
            return
        FanProfile.objects.filter(pk=fan.pk).update(total_time_seconds=F("total_time_seconds") + seconds)
        act = FanActivity.objects.filter(fan=fan, url=unquote(path)[:500]).order_by("-visited_at").first()
        if act:
            FanActivity.objects.filter(pk=act.pk).update(duration_seconds=F("duration_seconds") + seconds)


def build_fan_stats(fan: FanProfile) -> dict[str, Any]:
    """Compute personal sports stats, tier progress, and top affinity for the Fan Profile card."""
    acts = FanActivity.objects.filter(fan=fan)
    counts = dict(acts.values("kind").annotate(c=Count("id")).values_list("kind", "c"))
    top_team_row = acts.filter(kind=FanActivity.Kind.TEAM).values("title", "url").annotate(c=Count("id")).order_by("-c").first()
    top_league_row = acts.filter(kind=FanActivity.Kind.LEAGUE).values("title", "url").annotate(c=Count("id")).order_by("-c").first()
    sec = fan.total_time_seconds
    time_fmt = f"{sec // 3600}س {(sec % 3600) // 60}د" if sec >= 3600 else (f"{sec // 60}د {sec % 60}ث" if sec >= 60 else f"{sec}ث")
    score = fan.total_page_views + (fan.total_visits * 3) + (sec // 120)
    progress = min(100, int(score / 80 * 100))
    return {
        "flag": country_code_to_flag(fan.country_code),
        "time_formatted": time_fmt,
        "matches_viewed": counts.get(FanActivity.Kind.MATCH, 0),
        "articles_read": counts.get(FanActivity.Kind.ARTICLE, 0),
        "teams_viewed": counts.get(FanActivity.Kind.TEAM, 0),
        "favorites_count": FanFavorite.objects.filter(fan=fan, is_active=True).count(),
        "searches_count": FanSearchLog.objects.filter(fan=fan, hidden_by_fan=False).count(),
        "top_team": top_team_row,
        "top_league": top_league_row,
        "tier_progress": progress,
    }


def build_for_you_feed(fan: FanProfile) -> dict[str, Any]:
    """Personalized matches & news feed based on the fan's favorites and browsing history."""
    fav_teams = [int(x) for x in FanFavorite.objects.filter(fan=fan, kind=FanFavorite.Kind.TEAM, is_active=True).values_list("object_id", flat=True) if x.isdigit()]
    fav_leagues = [int(x) for x in FanFavorite.objects.filter(fan=fan, kind=FanFavorite.Kind.LEAGUE, is_active=True).values_list("object_id", flat=True) if x.isdigit()]
    now = timezone.now()
    m_qs = Match.objects.filter(is_hidden=False, kickoff_at__gte=now - timedelta(days=1), kickoff_at__lte=now + timedelta(days=5)).select_related("home_team", "away_team", "league")
    if fav_teams or fav_leagues:
        m_qs = m_qs.filter(Q(home_team_id__in=fav_teams) | Q(away_team_id__in=fav_teams) | Q(league_id__in=fav_leagues))
    matches = [
        {
            "id": m.pk, "league": m.league.name_ar or m.league.name if m.league else "",
            "home": m.home_team.name_ar or m.home_team.name, "away": m.away_team.name_ar or m.away_team.name,
            "score": f"{m.home_score} - {m.away_score}" if m.home_score is not None else timezone.localtime(m.kickoff_at).strftime("%H:%M"),
            "clock": m.clock_badge_text, "url": reverse("portal:match_detail", args=[m.pk]),
        }
        for m in m_qs.order_by("kickoff_at")[:6]
    ]
    a_qs = Article.objects.filter(status=Article.StatusChoices.PUBLISHED).select_related("league")
    if fav_leagues:
        pref_a = list(a_qs.filter(league_id__in=fav_leagues).order_by("-published_at")[:6])
        articles_objs = pref_a if len(pref_a) >= 3 else list(a_qs.order_by("-published_at")[:6])
    else:
        articles_objs = list(a_qs.order_by("-published_at")[:6])
    articles = [
        {"title": a.title, "url": reverse("portal:article_detail", args=[a.slug]), "league": a.league.name_ar if a.league else "أخبار الرياضة", "views": a.views_count}
        for a in articles_objs
    ]
    return {"matches": matches, "articles": articles}
