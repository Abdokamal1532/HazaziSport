"""100% Dynamic SofaScore Bootstrap: discovers Leagues, Standings, Teams, Venues, Full Squads & Live Matches."""

import time
from collections.abc import Callable
from contextlib import suppress
from datetime import UTC, date, datetime, timedelta
from typing import Any

from django.db import OperationalError
from django.utils import timezone

from apps.leagues.models import League, Season, Standing
from apps.matches.models import Match
from apps.players.models import Player
from apps.sync.mappings.positions import map_country_iso, map_position
from apps.sync.providers.base import ProviderError
from apps.sync.providers.sofascore import SofaScoreProvider, cache_sofascore_image
from apps.sync.services.sofascore_apply import apply_sofascore_header, sync_match_from_sofascore
from apps.sync.tasks.sofascore_history import ingest_season_events
from apps.teams.models import Team, Venue


def _ar(obj: dict[str, Any]) -> str:
    return str(((obj.get("fieldTranslations") or {}).get("nameTranslation") or {}).get("ar") or "").strip()


def _ts_to_date(ts: Any) -> date | None:
    if ts:
        with suppress(ValueError, TypeError, OSError):
            return datetime.fromtimestamp(int(ts), tz=UTC).date()
    return None


def discover_tournaments_dynamic(provider: SofaScoreProvider, max_categories: int = 0) -> list[dict[str, Any]]:
    """Dynamically discover tournaments from SofaScore (ZERO hardcoded IDs): default top + categories + live."""
    by_id: dict[int, dict[str, Any]] = {}
    with suppress(ProviderError):
        for ut in provider.fetch_default_tournaments("EG").get("uniqueTournaments") or []:
            if ut.get("id"):
                by_id[int(ut["id"])] = ut
    with suppress(ProviderError):
        for ev in provider.fetch_live_events().get("events") or []:
            ut = (ev.get("tournament") or {}).get("uniqueTournament") or {}
            if ut.get("id") and int(ut["id"]) not in by_id:
                by_id[int(ut["id"])] = ut
    if max_categories != 0:
        cats: list[dict[str, Any]] = []
        with suppress(ProviderError):
            cats = provider.fetch_categories().get("categories") or []
        cats.sort(key=lambda c: int(c.get("priority") or 0), reverse=True)
        chosen = cats if max_categories < 0 else cats[:max_categories]
        for cat in chosen:
            if not cat.get("id"):
                continue
            with suppress(ProviderError):
                for grp in provider.fetch_category_tournaments(cat["id"]).get("groups") or []:
                    for ut in grp.get("uniqueTournaments") or []:
                        if ut.get("id") and int(ut["id"]) not in by_id:
                            by_id[int(ut["id"])] = ut
    return list(by_id.values())


def _upsert_venue(ven: dict[str, Any], country: str) -> Venue | None:
    name = ((ven.get("stadium") or {}).get("name") or ven.get("name") or "").strip()[:160]
    if not name:
        return None
    vid, cap, coords = str(ven.get("id") or ""), (ven.get("stadium") or {}).get("capacity") or ven.get("capacity"), ven.get("venueCoordinates") or {}
    defaults = {
        "city": str((ven.get("city") or {}).get("name") or "")[:120],
        "country": map_country_iso(str((ven.get("country") or {}).get("alpha2") or country)),
        "capacity": int(cap) if cap and str(cap).isdigit() else None,
        "latitude": float(coords["latitude"]) if coords.get("latitude") is not None else None,
        "longitude": float(coords["longitude"]) if coords.get("longitude") is not None else None,
        "raw_api_data": ven,
    }
    return (Venue.objects.update_or_create(sofascore_id=vid, defaults={"name": name, **defaults}) if vid else Venue.objects.update_or_create(name=name, defaults=defaults))[0]


def _upsert_team_full(provider: SofaScoreProvider, tm_id: int, fallback: dict[str, Any], country: str) -> tuple[Team, bool]:
    raw_wrap: dict[str, Any] = {}
    with suppress(ProviderError):
        raw_wrap = provider.fetch_team(tm_id)
    tm = raw_wrap.get("team") or fallback or {}
    en_name, mgr = str(tm.get("name") or tm.get("fullName") or fallback.get("name") or f"Team {tm_id}")[:160], tm.get("manager") or {}
    mgr_id, colors_obj, founded_dt = mgr.get("id"), tm.get("teamColors") or {}, _ts_to_date(tm.get("foundationDateTimestamp"))
    cache_sofascore_image("team", tm_id)
    if mgr_id:
        cache_sofascore_image("manager", mgr_id)
    return Team.objects.update_or_create(
        sofascore_id=str(tm_id),
        defaults={
            "name": en_name, "name_ar": (_ar(tm) or _ar(fallback))[:160],
            "short_name": str(tm.get("nameCode") or tm.get("shortName") or en_name[:3]).upper()[:12],
            "country": map_country_iso(str((tm.get("country") or {}).get("alpha2") or country)),
            "logo_url": f"/dashboard/sync/sofa-img/team/{tm_id}/",
            "colors": [c for c in (colors_obj.get("primary"), colors_obj.get("secondary")) if c],
            "founded": founded_dt.year if founded_dt else None,
            "coach_name": str(mgr.get("name") or "")[:140], "coach_name_ar": _ar(mgr)[:140],
            "coach_photo_url": f"/dashboard/sync/sofa-img/manager/{mgr_id}/" if mgr_id else "",
            "user_count": int(tm["userCount"]) if tm.get("userCount") is not None else None,
            "venue": _upsert_venue(tm.get("venue") or {}, country), "raw_api_data": tm, "source": Team.SourceChoices.SOFASCORE,
        },
    )


def _sync_team_squad_sofascore(provider: SofaScoreProvider, team: Team) -> tuple[int, int]:
    """Read ONLY players[] from /team/{id}/players (strictly ignoring foreignPlayers & nationalPlayers)."""
    raw: dict[str, Any] = {}
    with suppress(ProviderError):
        raw = provider.fetch_team_players(team.sofascore_id)
    created, updated = 0, 0
    for item in raw.get("players") or []:
        p = item.get("player") or {}
        pid, en_name = p.get("id"), str(p.get("name") or p.get("shortName") or "").strip()[:160]
        if not pid or not en_name:
            continue
        jersey, mv_raw, inj, pos_list = str(p.get("jerseyNumber") or p.get("shirtNumber") or ""), p.get("proposedMarketValueRaw") or {}, p.get("injury") or {}, list(p.get("positionsDetailed") or [])
        mv_val = mv_raw.get("value") or p.get("proposedMarketValue")
        p_defaults = {
            "name": en_name, "name_ar": _ar(p)[:160], "short_name": str(p.get("shortName") or "")[:80], "team": team,
            "position": map_position(str(p.get("position") or "")), "position_detail": ", ".join(pos_list)[:80], "positions_detailed": pos_list,
            "shirt_number": int(jersey) if jersey.isdigit() else None, "height": f"{p['height']} cm" if p.get("height") else "",
            "preferred_foot": str(p.get("preferredFoot") or "")[:32], "birth_date": _ts_to_date(p.get("dateOfBirthTimestamp")),
            "nationality": map_country_iso(str((p.get("country") or {}).get("alpha2") or "")),
            "market_value": int(mv_val) if mv_val is not None else None, "market_value_currency": str(mv_raw.get("currency") or "EUR")[:8] if mv_val else "",
            "contract_until": _ts_to_date(p.get("contractUntilTimestamp")), "injury_reason": str(inj.get("reason") or "")[:160],
            "injury_status": str(inj.get("status") or "")[:60], "injury_expected_return": _ts_to_date(inj.get("endDateTimestamp")),
            "user_count": int(p["userCount"]) if p.get("userCount") is not None else None, "thumb": f"/dashboard/sync/sofa-img/player/{pid}/",
            "raw_api_data": p, "source": Player.SourceChoices.SOFASCORE,
        }
        for attempt in range(3):
            try:
                _, is_new = Player.objects.update_or_create(sofascore_id=str(pid), defaults=p_defaults)
                created, updated = (created + 1, updated) if is_new else (created, updated + 1)
                break
            except OperationalError:
                if attempt == 2:
                    raise
                time.sleep(0.5 * (attempt + 1))
    return created, updated


def sync_sofascore_live_and_scheduled(provider: SofaScoreProvider, max_live_details: int = 12) -> tuple[int, int]:
    """Dynamically ingest ALL currently live matches + today/tomorrow scheduled matches from SofaScore."""
    today = timezone.now().date()
    events: list[dict[str, Any]] = []
    with suppress(ProviderError):
        events.extend(provider.fetch_live_events().get("events") or [])
    for d in (today, today + timedelta(days=1)):
        with suppress(ProviderError):
            events.extend(provider.fetch_scheduled_events(d.strftime("%Y-%m-%d")).get("events") or [])

    seen: set[str] = set()
    created, updated, live_detailed = 0, 0, 0
    for ev in events:
        ev_id = str(ev.get("id") or "")
        if not ev_id or ev_id in seen:
            continue
        seen.add(ev_id)
        ut = (ev.get("tournament") or {}).get("uniqueTournament") or {}
        tid = str(ut.get("id") or "")
        h_raw, a_raw = ev.get("homeTeam") or {}, ev.get("awayTeam") or {}
        h_id, a_id = str(h_raw.get("id") or ""), str(a_raw.get("id") or "")
        if not tid or not h_id or not a_id:
            continue
        cat_obj = ut.get("category") or {}
        cat_iso = map_country_iso(str(cat_obj.get("alpha2") or ""))
        cat_label = (_ar(cat_obj) or str(cat_obj.get("name") or ""))[:80]
        league, _ = League.objects.get_or_create(
            sofascore_id=tid,
            defaults={"name": str(ut.get("name") or f"League {tid}")[:160], "name_ar": _ar(ut)[:160], "country": cat_iso, "country_name": cat_label, "logo_url": f"/dashboard/sync/sofa-img/unique-tournament/{tid}/", "source": "sofascore"},
        )
        home_t, _ = Team.objects.get_or_create(
            sofascore_id=h_id,
            defaults={"name": str(h_raw.get("name") or "")[:160], "name_ar": _ar(h_raw)[:160], "logo_url": f"/dashboard/sync/sofa-img/team/{h_id}/", "source": "sofascore"},
        )
        away_t, _ = Team.objects.get_or_create(
            sofascore_id=a_id,
            defaults={"name": str(a_raw.get("name") or "")[:160], "name_ar": _ar(a_raw)[:160], "logo_url": f"/dashboard/sync/sofa-img/team/{a_id}/", "source": "sofascore"},
        )
        kickoff = datetime.fromtimestamp(int(ev.get("startTimestamp") or 0), tz=UTC) if ev.get("startTimestamp") else timezone.now()
        match, is_new = Match.objects.update_or_create(
            sofascore_id=ev_id,
            defaults={"league": league, "home_team": home_t, "away_team": away_t, "kickoff_at": kickoff, "round": str((ev.get("roundInfo") or {}).get("round") or "")[:64], "source": Match.SourceChoices.SOFASCORE},
        )
        apply_sofascore_header(match, ev)
        if match.is_live_now and live_detailed < max_live_details:
            sync_match_from_sofascore(match, event=ev, include_lineups=True)
            live_detailed += 1
        created, updated = (created + 1, updated) if is_new else (created, updated + 1)
    return created, updated


def run_sofascore_initial_bootstrap(params: dict[str, Any] | None = None, on_progress: Callable[..., None] | None = None) -> dict[str, Any]:
    """100% Dynamic one-click bootstrap: Leagues + Standings + Teams + Venues + Full Squads + Live Matches."""
    provider, cfg = SofaScoreProvider(), params or {}
    tournaments = discover_tournaments_dynamic(provider, max_categories=int(cfg.get("max_categories", 8)))
    if not tournaments:
        raise ProviderError("forbidden", "SofaScore أعاد 403 (حماية challenge على الـ IP الحالي) — تم الإيقاف بدون التحويل لأي مزوّد آخر. أعد المحاولة لاحقاً بعد زوال التقييد عن الـ IP.", "SofaScore 403 challenge")
    recent_sids = set(League.objects.filter(last_synced_at__gte=timezone.now() - timedelta(hours=24)).exclude(sofascore_id__isnull=True).values_list("sofascore_id", flat=True))
    tournaments = [ut for ut in tournaments if str(ut.get("id") or "") not in recent_sids][: max(1, int(cfg.get("max_leagues", 5)))]
    if len(tournaments) == 0:
        return {"created": 0, "updated": 0, "pending": 0, "description": "جميع الدوريات المكتشفة محدّثة بالفعل خلال آخر 24 ساعة ✔", "samples": []}
    total, created_all, updated_all, samples = max(1, len(tournaments)), 0, 0, []
    if on_progress:
        on_progress(1, "جلب كل المباريات المباشرة الآن أولاً...", "▶ جلب اللايف ومباريات اليوم من SofaScore", 0, 0)
    created_all, updated_all = sync_sofascore_live_and_scheduled(provider)

    for idx, ut in enumerate(tournaments, start=1):
        tid, en, ar = int(ut["id"]), str(ut.get("name") or f"League {ut['id']}")[:160], _ar(ut)[:160]
        cat_obj = ut.get("category") or {}
        label, country = ar or en, map_country_iso(str(cat_obj.get("alpha2") or ""))
        cat_label = (_ar(cat_obj) or str(cat_obj.get("name") or ""))[:80]
        if on_progress:
            on_progress(int((idx - 0.8) / total * 88), f"جلب دوري {label} وترتيبه ({idx}/{total})...", f"▶ دوري {label} (#{tid})", created_all, updated_all)
        cache_sofascore_image("unique-tournament", tid)
        league, is_new_lg = League.objects.update_or_create(
            sofascore_id=str(tid),
            defaults={"name": en, "name_ar": ar, "country": country, "country_name": cat_label, "logo_url": f"/dashboard/sync/sofa-img/unique-tournament/{tid}/", "is_featured": idx <= 10, "source": League.SourceChoices.SOFASCORE},
        )
        created_all += int(is_new_lg)
        seasons: list[dict[str, Any]] = []
        with suppress(ProviderError):
            seasons = provider.fetch_tournament_seasons(tid).get("seasons") or []
        if not seasons:
            continue
        sid, s_label = seasons[0].get("id"), str(seasons[0].get("year") or seasons[0].get("name") or "current")[:32]
        League.objects.filter(pk=league.pk).update(sofascore_season_id=str(sid), updated_at=timezone.now())
        season, _ = Season.objects.get_or_create(league=league, label=s_label, defaults={"is_current": True})
        standings_raw: dict[str, Any] = {}
        with suppress(ProviderError):
            standings_raw = provider.fetch_standings(tid, sid)
        rows, lg_players = ((standings_raw.get("standings") or [{}])[0]).get("rows") or [], 0
        for row in rows:
            tm_raw = row.get("team") or {}
            if not (tm_id := tm_raw.get("id")):
                continue
            team, is_new_t = _upsert_team_full(provider, int(tm_id), tm_raw, country)
            created_all, updated_all = (created_all + 1, updated_all) if is_new_t else (created_all, updated_all + 1)
            Standing.objects.update_or_create(season=season, team=team, defaults={"rank": int(row.get("position") or 1), "played": int(row.get("matches") or 0), "won": int(row.get("wins") or 0), "drawn": int(row.get("draws") or 0), "lost": int(row.get("losses") or 0), "goals_for": int(row.get("scoresFor") or 0), "goals_against": int(row.get("scoresAgainst") or 0), "goal_diff": int(row.get("scoresFor") or 0) - int(row.get("scoresAgainst") or 0), "points": int(row.get("points") or 0), "source": Standing.SourceChoices.SOFASCORE})
            c_p, u_p = _sync_team_squad_sofascore(provider, team)
            created_all, updated_all, lg_players = created_all + c_p, updated_all + u_p, lg_players + c_p + u_p
        c_ev, u_ev = ingest_season_events(provider, league, season, sid, include_next=True, max_pages=15)
        League.objects.filter(pk=league.pk).update(last_synced_at=timezone.now())
        created_all, updated_all = created_all + c_ev, updated_all + u_ev
        if len(samples) < 20:
            samples.append({"type": "دوري + فرق + مباريات", "title": label, "meta": f"{len(rows)} نادي · 👥 {lg_players} لاعب · ⚽ {c_ev} مباراة"})
        if on_progress:
            on_progress(int(idx / total * 95), f"اكتمل {label}: {len(rows)} نادي · {lg_players} لاعب · {c_ev} مباراة", f"✔ {label}: {len(rows)} نادي · {lg_players} لاعب · {c_ev} مباراة", created_all, updated_all)
    return {"created": created_all, "updated": updated_all, "pending": 0, "description": f"اكتمل الجلب الشامل الديناميكي من SofaScore: {len(tournaments)} دوري · +{created_all} جديد · ↻ {updated_all} محدَّث (بالعربي + كل الصور والمباريات).", "samples": samples}
