"""Fetch ALL upcoming matches + 15 years of historical matches per league from SofaScore (fast bulk/resumable)."""

from collections.abc import Callable
from contextlib import suppress
from datetime import UTC, datetime
from typing import Any

from django.db import transaction
from django.utils import timezone

from apps.leagues.models import League, Season
from apps.matches.models import Match
from apps.sync.providers.base import ProviderError
from apps.sync.providers.sofascore import SofaScoreProvider
from apps.teams.models import Team


def _ar(obj: dict[str, Any]) -> str:
    return str(((obj.get("fieldTranslations") or {}).get("nameTranslation") or {}).get("ar") or "").strip()


def _status_from_sofa(ev: dict[str, Any]) -> tuple[str, int | None]:
    st_type = ((ev.get("status") or {}).get("type") or "").lower()
    st_desc = ((ev.get("status") or {}).get("description") or "").lower()
    if st_type == "finished":
        return Match.StatusChoices.FINISHED, 90
    if st_type == "inprogress":
        if "halftime" in st_desc or "half-time" in st_desc or st_desc == "ht":
            return Match.StatusChoices.HALFTIME, 45
        return Match.StatusChoices.LIVE, None
    if st_type == "postponed":
        return Match.StatusChoices.POSTPONED, None
    if st_type in ("canceled", "cancelled"):
        return Match.StatusChoices.CANCELLED, None
    return Match.StatusChoices.SCHEDULED, None


def _ensure_team(raw: dict[str, Any], teams_by_sid: dict[str, Team]) -> Team | None:
    tid = str(raw.get("id") or "")
    if not tid:
        return None
    if tid in teams_by_sid:
        return teams_by_sid[tid]
    team, _ = Team.objects.get_or_create(
        sofascore_id=tid,
        defaults={
            "name": str(raw.get("name") or f"Team {tid}")[:160],
            "name_ar": _ar(raw)[:160],
            "short_name": str(raw.get("nameCode") or raw.get("shortName") or "")[:12],
            "logo_url": f"/dashboard/sync/sofa-img/team/{tid}/",
            "source": Team.SourceChoices.SOFASCORE,
        },
    )
    teams_by_sid[tid] = team
    return team


def ingest_season_events(
    provider: SofaScoreProvider,
    league: League,
    season: Season,
    sid: str | int,
    include_next: bool = True,
    max_pages: int = 25,
    teams_by_sid: dict[str, Team] | None = None,
    existing_match_sids: set[str] | None = None,
) -> tuple[int, int]:
    """Paginate through ALL upcoming (events/next) and finished (events/last) matches for one season."""
    if teams_by_sid is None:
        teams_by_sid = {t.sofascore_id: t for t in Team.objects.exclude(sofascore_id__isnull=True).exclude(sofascore_id="") if t.sofascore_id}
    if existing_match_sids is None:
        existing_match_sids = set(Match.objects.exclude(sofascore_id__isnull=True).exclude(sofascore_id="").values_list("sofascore_id", flat=True))

    endpoints = [("next", provider.fetch_season_events_next), ("last", provider.fetch_season_events_last)] if include_next else [("last", provider.fetch_season_events_last)]
    created, updated = 0, 0
    to_create: list[Match] = []

    for mode, fetch_fn in endpoints:
        for page in range(max_pages):
            data: dict[str, Any] = {}
            with suppress(ProviderError):
                data = fetch_fn(league.sofascore_id, sid, page)
            events = data.get("events") or []
            if not events:
                break
            for ev in events:
                ev_id = str(ev.get("id") or "")
                if not ev_id:
                    continue
                status, minute = _status_from_sofa(ev)
                h_sc = (ev.get("homeScore") or {}).get("current")
                a_sc = (ev.get("awayScore") or {}).get("current")
                kickoff = datetime.fromtimestamp(int(ev.get("startTimestamp") or 0), tz=UTC) if ev.get("startTimestamp") else timezone.now()
                rnd = str((ev.get("roundInfo") or {}).get("round") or "")[:64]

                if ev_id in existing_match_sids:
                    if mode == "next" or status in (Match.StatusChoices.LIVE, Match.StatusChoices.HALFTIME):
                        Match.objects.filter(sofascore_id=ev_id).update(
                            status=status, home_score=int(h_sc) if h_sc is not None else None,
                            away_score=int(a_sc) if a_sc is not None else None, kickoff_at=kickoff, updated_at=timezone.now(),
                        )
                        updated += 1
                    continue

                home_t = _ensure_team(ev.get("homeTeam") or {}, teams_by_sid)
                away_t = _ensure_team(ev.get("awayTeam") or {}, teams_by_sid)
                if not home_t or not away_t:
                    continue
                to_create.append(Match(
                    sofascore_id=ev_id, league=league, season=season, round=rnd,
                    home_team=home_t, away_team=away_t, kickoff_at=kickoff, status=status, minute=minute,
                    home_score=int(h_sc) if h_sc is not None else None,
                    away_score=int(a_sc) if a_sc is not None else None,
                    source=Match.SourceChoices.SOFASCORE,
                ))
                existing_match_sids.add(ev_id)
                created += 1
            if not data.get("hasNextPage"):
                break

    if to_create:
        with transaction.atomic():
            Match.objects.bulk_create(to_create, ignore_conflicts=True, batch_size=500)
    return created, updated


def run_sofascore_15y_history(
    params: dict[str, Any] | None = None,
    on_progress: Callable[..., None] | None = None,
) -> dict[str, Any]:
    """Fetch ALL upcoming matches + up to 15 past seasons of matches for every SofaScore league in DB."""
    provider = SofaScoreProvider()
    years_back = int((params or {}).get("seasons_limit", 15))
    leagues = list(League.objects.exclude(sofascore_id__isnull=True).exclude(sofascore_id="").order_by("-is_featured", "id"))
    if not leagues:
        return {"created": 0, "updated": 0, "pending": 0, "description": "لا توجد دوريات SofaScore في القاعدة بعد — اضغط «جلب شامل لأول مرة» أولاً."}

    teams_by_sid = {t.sofascore_id: t for t in Team.objects.exclude(sofascore_id__isnull=True).exclude(sofascore_id="") if t.sofascore_id}
    existing_match_sids = set(Match.objects.exclude(sofascore_id__isnull=True).exclude(sofascore_id="").values_list("sofascore_id", flat=True))
    total = len(leagues)
    created_all, updated_all = 0, 0
    samples: list[dict[str, str]] = []

    for idx, league in enumerate(leagues, start=1):
        label = league.name_ar or league.name
        seasons: list[dict[str, Any]] = []
        with suppress(ProviderError):
            seasons = (provider.fetch_tournament_seasons(league.sofascore_id).get("seasons") or [])[:years_back]
        lg_created = 0
        for s_idx, s_raw in enumerate(seasons):
            sid = s_raw.get("id")
            if not sid:
                continue
            s_label = str(s_raw.get("year") or s_raw.get("name") or sid)[:32]
            season, _ = Season.objects.get_or_create(league=league, label=s_label, defaults={"is_current": s_idx == 0})
            if on_progress:
                pct = int(((idx - 1) + (s_idx / max(1, len(seasons)))) / total * 96)
                on_progress(max(1, pct), f"جلب مباريات {label} — موسم {s_label} ({idx}/{total})...", f"▶ {label} ({s_label})", created_all, updated_all)
            c, u = ingest_season_events(
                provider, league, season, sid, include_next=(s_idx == 0),
                teams_by_sid=teams_by_sid, existing_match_sids=existing_match_sids,
            )
            created_all, updated_all, lg_created = created_all + c, updated_all + u, lg_created + c
        if len(samples) < 20:
            samples.append({"type": f"أرشيف {len(seasons)} موسم", "title": label, "meta": f"+{lg_created} مباراة محفوظة"})
    return {
        "created": created_all, "updated": updated_all, "pending": 0,
        "description": f"اكتمل جلب كل المباريات القادمة + أرشيف {years_back} سنة لـ {total} دوري: +{created_all} مباراة جديدة · ↻ {updated_all} محدَّثة.",
        "samples": samples,
    }
