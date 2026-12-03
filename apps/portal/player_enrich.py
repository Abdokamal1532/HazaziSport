"""On-Demand Player Deep Enrich (Match Log Starter/Sub/Bench, Radar Attributes, Strengths, Transfers & National Stats)."""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from datetime import UTC, date, datetime
from typing import Any

from django.core.cache import cache
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone

from apps.leagues.models import Standing
from apps.matches.models import Match
from apps.players.models import Player
from apps.portal.live_trace import trace_box
from apps.portal.players_service import format_market_value
from apps.sync.providers.sofascore import SofaScoreProvider

_LOCK_TTL = 300
_CHAR_AR = {
    1: "التسديد من بعيد", 2: "دقة التمرير", 3: "التمريرات البينية", 4: "المراوغة",
    5: "الكرات العالية", 6: "الكرات الثابتة", 7: "الكرات العرضية", 8: "التدخلات الدفاعية",
    9: "الاعتراضات", 10: "إنهاء الهجمات", 11: "السرعة", 12: "الالتحامات البدنية",
    13: "صناعة اللعب", 14: "الاستمرارية", 15: "التصديات القريبة", 16: "التصديات البعيدة",
    17: "ردة الفعل", 18: "التعامل مع العرضيات", 19: "التوزيع بالقدم", 20: "ضربات الجزاء",
    21: "الضغط العالي", 22: "الانضباط", 23: "التمركز", 24: "اللعب بالرأس",
}


def player_needs_enrich(player: Player) -> bool:
    """Instant 0-HTTP check whether a player is missing enriched match log / attributes / transfers."""
    if not player.sofascore_id or not str(player.sofascore_id).isdigit():
        return False
    ss = player.season_stats if isinstance(player.season_stats, dict) else {}
    return not bool(ss.get("enriched_at"))


def _parse_match_log(raw: dict[str, Any]) -> list[dict[str, Any]]:
    events = raw.get("events") or []
    stats_map = raw.get("statisticsMap") or {}
    bench_map = raw.get("onBenchMap") or {}
    inc_map = raw.get("incidentsMap") or {}
    sids = [str(e.get("id")) for e in events if e.get("id")]
    local_map = dict(Match.objects.filter(sofascore_id__in=sids).values_list("sofascore_id", "id")) if sids else {}

    out: list[dict[str, Any]] = []
    for ev in events[:30]:
        eid = str(ev.get("id") or "")
        st = stats_map.get(eid) or {}
        on_bench = bool(bench_map.get(eid))
        mins = int(st.get("minutesPlayed") or 0)
        rating = st.get("rating")
        if on_bench and mins == 0:
            role_code, role_ar = "bench", "على الدكة"
        elif on_bench and mins > 0:
            role_code, role_ar = "sub", "دخل بديلاً"
        elif mins > 0 or rating:
            role_code, role_ar = "starter", "أساسي"
        else:
            role_code, role_ar = "bench", "احتياطي"

        incs_raw = inc_map.get(eid)
        if isinstance(incs_raw, dict):
            goals = int(incs_raw.get("goals") or 0)
            yellows = int(incs_raw.get("yellowCards") or 0)
            reds = int(incs_raw.get("redCards") or 0)
        elif isinstance(incs_raw, list):
            goals = sum(1 for i in incs_raw if isinstance(i, dict) and i.get("incidentType") == "goal")
            yellows = sum(1 for i in incs_raw if isinstance(i, dict) and i.get("incidentClass") == "yellow")
            reds = sum(1 for i in incs_raw if isinstance(i, dict) and i.get("incidentClass") in ("red", "yellowRed"))
        else:
            goals, yellows, reds = 0, 0, 0
        ts = ev.get("startTimestamp") or 0
        d_str = datetime.fromtimestamp(ts, tz=UTC).strftime("%Y-%m-%d") if ts else ""
        h_name = (ev.get("homeTeam") or {}).get("name") or ""
        a_name = (ev.get("awayTeam") or {}).get("name") or ""
        h_sc = (ev.get("homeScore") or {}).get("display")
        a_sc = (ev.get("awayScore") or {}).get("display")
        lg_name = (ev.get("tournament") or {}).get("name") or ""
        local_pk = local_map.get(eid)
        out.append({
            "date": d_str, "league": lg_name[:40],
            "home": h_name[:32], "away": a_name[:32],
            "score": f"{h_sc} - {a_sc}" if h_sc is not None and a_sc is not None else "—",
            "role": role_code, "role_ar": role_ar,
            "minutes": mins, "rating": round(float(rating), 1) if rating else None,
            "goals": goals, "yellows": yellows, "reds": reds,
            "url": reverse("portal:match_detail", args=[local_pk]) if local_pk else "",
        })
    return out


def _parse_radar(raw: dict[str, Any], is_gk: bool) -> dict[str, Any]:
    ov = (raw.get("playerAttributeOverviews") or [{}])[0]
    avg = (raw.get("averageAttributeOverviews") or [{}])[0]
    if not ov:
        return {}
    if is_gk:
        pairs = [("التصدي", "saves"), ("التمركز", "anticipation"), ("التكتيك", "tactical"), ("التوزيع", "ballDistribution"), ("الكرات العالية", "aerial")]
    else:
        pairs = [("الهجوم", "attacking"), ("المهارة", "technical"), ("التكتيك", "tactical"), ("الدفاع", "defending"), ("الإبداع", "creativity")]
    labels = [lbl for lbl, _ in pairs]
    vals = [int(ov.get(k) or 0) for _, k in pairs]
    avg_vals = [int(avg.get(k) or 0) for _, k in pairs]
    return {"labels": labels, "values": vals, "average": avg_vals} if any(vals) else {}


def _parse_transfers(raw: dict[str, Any]) -> list[dict[str, Any]]:
    rows = raw.get("transferHistory") or []
    out: list[dict[str, Any]] = []
    for t in rows[:15]:
        ts = t.get("transferDateTimestamp") or 0
        d_str = datetime.fromtimestamp(ts, tz=UTC).strftime("%Y-%m-%d") if ts else ""
        fee = t.get("transferFee") or 0
        fee_desc = t.get("transferFeeDescription") or (format_market_value(fee) if fee else "انتقال حر / إعارة")
        out.append({
            "date": d_str,
            "from_team": (t.get("fromTeamName") or (t.get("transferFrom") or {}).get("name") or "—")[:40],
            "to_team": (t.get("toTeamName") or (t.get("transferTo") or {}).get("name") or "—")[:40],
            "fee": str(fee_desc)[:30],
        })
    return out


def maybe_enrich_player(player: Player) -> bool:
    """Fetch Match Log, Radar Attributes, Characteristics, Transfers & National Stats from SofaScore once."""
    t0 = time.perf_counter()
    label = f"Player #{player.pk} ({player.name_ar or player.name}) | sofascore_id={player.sofascore_id or 'NONE'}"
    if not player_needs_enrich(player):
        trace_box("ENRICH PLAYER", "SKIPPED (Already enriched in DB)", [label], color="dim")
        return False
    if not cache.add(f"portal:on_demand:player:{player.pk}", 1, _LOCK_TTL):
        trace_box("ENRICH PLAYER", "SKIPPED (5-min Cooldown Lock)", [label], color="yellow")
        return False

    sid = str(player.sofascore_id)
    provider = SofaScoreProvider(calm_mode=False)
    endpoints = {
        "events": f"player/{sid}/events/last/0",
        "attrs": f"player/{sid}/attribute-overviews",
        "char": f"player/{sid}/characteristics",
        "transfers": f"player/{sid}/transfer-history",
        "nat": f"player/{sid}/national-team-statistics",
    }

    def _get(path: str) -> dict[str, Any]:
        with suppress(Exception):
            return provider.request(path)
        return {}

    with ThreadPoolExecutor(max_workers=5) as pool:
        futs = {k: pool.submit(_get, u) for k, u in endpoints.items()}
        res = {k: f.result() for k, f in futs.items()}

    is_gk = (player.position or "").upper() == "GK"
    match_log = _parse_match_log(res["events"])
    radar = _parse_radar(res["attrs"], is_gk=is_gk)
    pos_list = [_CHAR_AR.get(int(c.get("type") or 0), f"ميزة #{c.get('type')}") for c in (res["char"].get("positive") or []) if c.get("type")]
    neg_list = [_CHAR_AR.get(int(c.get("type") or 0), f"نقطة #{c.get('type')}") for c in (res["char"].get("negative") or []) if c.get("type")]
    transfers = _parse_transfers(res["transfers"])
    nat_raw = (res["nat"].get("statistics") or [{}])[0] if isinstance(res["nat"].get("statistics"), list) and res["nat"].get("statistics") else {}
    nat_stats = {
        "team": (nat_raw.get("team") or {}).get("name") or "",
        "appearances": int(nat_raw.get("appearances") or 0),
        "goals": int(nat_raw.get("goals") or 0),
    } if nat_raw else {}

    has_any_data = bool(match_log or radar or pos_list or neg_list or transfers or nat_stats)
    ms = int((time.perf_counter() - t0) * 1000)
    if not has_any_data:
        trace_box("ENRICH PLAYER", "SofaScore returned EMPTY (HTTP 403 / rate limit)", [label, f"Not saved so it auto-retries | Elapsed={ms}ms"], color="red")
        return False

    ss = dict(player.season_stats) if isinstance(player.season_stats, dict) else {}
    ss.update({"enriched_at": timezone.now().isoformat(), "match_log": match_log, "radar": radar, "strengths": pos_list[:6], "weaknesses": neg_list[:4], "national_stats": nat_stats})
    player.season_stats = ss
    if transfers:
        player.transfers_history = transfers
    player.save(update_fields=["season_stats", "transfers_history", "updated_at"])
    trace_box("ENRICH PLAYER", "SofaScore API (5 parallel endpoints) → Neon PostgreSQL", [label, f"matches={len(match_log)} | radar={bool(radar)} | transfers={len(transfers)} | nat={bool(nat_stats)} | Elapsed={ms}ms"], color="green")
    return True


def build_player_rich_context(player: Player) -> dict[str, Any]:
    """Build template-ready rich player profile data from DB fields (0 HTTP calls)."""
    age = None
    if player.birth_date:
        today = date.today()
        age = today.year - player.birth_date.year - ((today.month, today.day) < (player.birth_date.month, player.birth_date.day))

    ss = player.season_stats if isinstance(player.season_stats, dict) else {}
    match_log = ss.get("match_log") or []
    starters_n = sum(1 for m in match_log if m.get("role") == "starter")
    subs_n = sum(1 for m in match_log if m.get("role") == "sub")
    bench_n = sum(1 for m in match_log if m.get("role") == "bench")
    total_mins = sum(int(m.get("minutes") or 0) for m in match_log)

    from apps.analytics.countries import COUNTRY_NAMES_AR
    from apps.analytics.geo import country_code_to_flag

    nat_raw = (player.nationality or "").strip()
    nat_code = nat_raw.upper() if len(nat_raw) == 2 else ""
    nat_ar = f"{country_code_to_flag(nat_code)} {COUNTRY_NAMES_AR.get(nat_code, nat_raw)}" if nat_code else nat_raw
    foot_map = {"right": "اليمنى", "left": "اليسرى", "both": "القدمان"}
    foot_ar = foot_map.get((player.preferred_foot or "").strip().lower(), player.preferred_foot or "")

    team_leagues, teammates = [], []
    if player.team_id:
        seen_lg: set[int] = set()
        for row in Standing.objects.filter(team_id=player.team_id).select_related("season__league").only("id", "rank", "season__league__id", "season__league__name", "season__league__name_ar", "season__league__slug", "season__league__logo_url").order_by("-season__is_current", "rank")[:12]:
            lg = row.season.league if row.season else None
            if lg and lg.pk not in seen_lg:
                seen_lg.add(lg.pk)
                team_leagues.append(lg)
        if len(team_leagues) < 6:
            for m_lg in Match.objects.filter(Q(home_team_id=player.team_id) | Q(away_team_id=player.team_id)).select_related("league").only("id", "league__id", "league__name", "league__name_ar", "league__slug", "league__logo_url").order_by("-kickoff_at")[:35]:
                lg = m_lg.league
                if lg and lg.pk not in seen_lg:
                    seen_lg.add(lg.pk)
                    team_leagues.append(lg)
                    if len(team_leagues) >= 6:
                        break
        teammates = list(Player.objects.filter(team_id=player.team_id).exclude(pk=player.pk).only("id", "name", "name_ar", "position", "shirt_number", "sofascore_id", "photo", "thumb", "cutout_url", "user_count").order_by("-user_count", "shirt_number")[:6])

    return {
        "age": age, "nationality_ar": nat_ar, "foot_ar": foot_ar,
        "team_leagues": team_leagues, "teammates": teammates,
        "market_value_fmt": format_market_value(player.market_value),
        "contract_until": player.contract_until,
        "match_log": match_log,
        "match_log_summary": {"total": len(match_log), "starters": starters_n, "subs": subs_n, "bench": bench_n, "minutes": total_mins},
        "radar": ss.get("radar") or {}, "strengths": ss.get("strengths") or [], "weaknesses": ss.get("weaknesses") or [],
        "national_stats": ss.get("national_stats") or {},
        "transfers": player.transfers_history if isinstance(player.transfers_history, list) else [],
        "needs_enrich": player_needs_enrich(player),
    }
