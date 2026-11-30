"""TheSportsDB V1 catalog ingestion: leagues -> teams (deduped) -> venues & players (atomic + in-memory)."""

from collections.abc import Callable
from typing import Any

from django.db import transaction

from apps.leagues.models import League
from apps.players.models import Player
from apps.sync.mappers import thesportsdb as mapper
from apps.sync.matching.resolver import resolve_player, resolve_team
from apps.sync.providers.base import ProviderError
from apps.sync.providers.thesportsdb import TheSportsDBProvider
from apps.sync.services.tsdb_ingest import apply_team_extras, upsert_league, upsert_venue
from apps.sync.tasks.thesportsdb_matches import ingest_events, ingest_table
from apps.teams.models import Team

Progress = Callable[..., None] | None

SEED_LEAGUE_IDS = [
    "4328", "4329", "4330", "4331", "4332", "4334", "4335", "4337", "4344", "4346", "4480", "4481",
    "4668", "4829", "4396", "4397", "4351", "4338", "4339", "4350", "4354", "4355", "4356", "4357",
]

TARGET_COUNTRIES = [
    "Saudi Arabia", "Egypt", "United Arab Emirates", "Qatar", "Morocco",
    "England", "Spain", "Italy", "Germany", "France",
]


def _tsdb_leagues() -> Any:
    return League.objects.exclude(thesportsdb_id__isnull=True).exclude(thesportsdb_id="")


def _eta_label(remaining_calls: int) -> str:
    mins = max(1, round((remaining_calls * 2.1) / 60))
    return f"المتبقي ~{mins} دقيقة"


class _Counter:
    def __init__(self, on_progress: Progress) -> None:
        self.created = 0
        self.updated = 0
        self.pending = 0
        self.samples: list[dict[str, str]] = []
        self.skipped: list[str] = []
        self.pct = 1
        self._cb = on_progress

    def add(self, created: bool) -> None:
        if created:
            self.created += 1
        else:
            self.updated += 1

    def sample(self, kind: str, title: str, meta: str) -> None:
        if len(self.samples) < 30:
            self.samples.append({"type": kind, "title": title, "meta": meta})

    def report(self, pct: float, step: str, log: str = "") -> None:
        if pct >= 0:
            self.pct = max(self.pct, min(99, int(pct)))
        if self._cb:
            self._cb(self.pct, step, log, self.created, self.updated)


def _safe(c: _Counter, label: str, fn: Callable[[], Any]) -> Any:
    try:
        return fn()
    except ProviderError as exc:
        c.skipped.append(f"{label}: {exc.ui_message}")
        c.report(-1, f"تخطي {label}", f"⚠ {label}: {exc.ui_message}")
        return None


def _save_league_row(p: TheSportsDBProvider, raw: dict[str, Any], seen: set[str], c: _Counter) -> int:
    lid = str(raw.get("idLeague") or "")
    if not lid or lid in seen or str(raw.get("strSport", "Soccer")).lower() != "soccer":
        return 0
    seen.add(lid)
    row = raw
    if "strBadge" not in raw and "strCountry" not in raw:
        full = _safe(c, f"league {raw.get('strLeague')}", lambda x=lid: p.lookup_league(x))
        found = (full or {}).get("leagues") or []
        row = found[0] if found else raw
    league, created = upsert_league(row)
    if league:
        c.add(created)
        c.sample("دوري (TheSportsDB)", league.name, f"{league.country or '—'} · شعار: {'✔' if league.logo_url else '—'}")
        return 1
    return 0


def _phase_leagues(p: TheSportsDBProvider, c: _Counter) -> None:
    """Stage 1: Flagship leagues + all_leagues + ONLY target Arab/European countries (no 250-country waste)."""
    seen: set[str] = set()
    c.report(2, "المرحلة 1/3: جلب الدوريات الرئيسية والعربية والأوروبية...", "▶ المرحلة 1: بدء جلب الدوريات (حفظ فوري)")

    for idx, lid in enumerate(SEED_LEAGUE_IDS, start=1):
        found = ((_safe(c, f"league {lid}", lambda x=lid: p.lookup_league(x)) or {}).get("leagues") or [None])[0]
        if found:
            with transaction.atomic():
                _save_league_row(p, found, seen, c)
        c.report(
            2 + idx / len(SEED_LEAGUE_IDS) * 8,
            f"المرحلة 1/3: الدوريات الرئيسية ({idx}/{len(SEED_LEAGUE_IDS)}) · حفظ {len(seen)} دوري",
            f"✔ الدوري #{lid}: {found.get('strLeague') if found else '—'}",
        )

    all_rows = (_safe(c, "all_leagues", p.fetch_all_leagues) or {}).get("leagues") or []
    with transaction.atomic():
        for raw in all_rows:
            _save_league_row(p, raw, seen, c)

    for idx, country in enumerate(TARGET_COUNTRIES, start=1):
        data = _safe(c, f"leagues {country}", lambda cn=country: p.fetch_leagues_by_country(cn))
        with transaction.atomic():
            saved_here = sum(_save_league_row(p, r, seen, c) for r in ((data or {}).get("countries") or []))
        c.report(
            10 + idx / len(TARGET_COUNTRIES) * 8,
            f"المرحلة 1/3: دوريات {country} ({idx}/{len(TARGET_COUNTRIES)}) · {_eta_label(len(TARGET_COUNTRIES) - idx)}",
            f"✔ {country}: {saved_here} دوري جديد",
        )
    c.report(18, f"اكتملت المرحلة 1/3: {len(seen)} دوري كرة قدم", f"✔ المرحلة 1: تم حفظ {len(seen)} دوري")


def _phase_teams(p: TheSportsDBProvider, c: _Counter) -> None:
    """Stage 2: fetch_teams_by_league ONLY (no duplicate country loop) with _teams_synced flag & atomic commits."""
    leagues = [lg for lg in _tsdb_leagues() if not (lg.raw_api_data or {}).get("_teams_synced")]
    existing_team_ids: set[str] = set(
        Team.objects.exclude(thesportsdb_id__isnull=True).exclude(thesportsdb_id="").values_list("thesportsdb_id", flat=True)
    )
    total = max(1, len(leagues))

    for idx, league in enumerate(leagues, start=1):
        c.report(
            18 + idx / total * 27,
            f"المرحلة 2/3: أندية {league.name} ({idx}/{total}) · {_eta_label(total - idx)}",
            f"طلب أندية {league.name}",
        )
        raw_teams = (_safe(c, f"teams {league.name}", lambda n=league.name: p.fetch_teams_by_league(n)) or {}).get("teams") or []
        with transaction.atomic():
            for raw in raw_teams:
                dtos = mapper.map_teams({"teams": [raw]})
                if not dtos:
                    continue
                dto = dtos[0]
                existed = dto.external_id in existing_team_ids
                team, pend = resolve_team(dto)
                if pend or not team:
                    c.pending += 1
                    continue
                existing_team_ids.add(dto.external_id)
                apply_team_extras(team, raw)
                c.add(not existed)
                c.sample("نادٍ (TheSportsDB)", team.name, f"{team.country or '—'} · شعار: {'✔' if team.logo_url else '—'}")
            league.raw_api_data = {**(league.raw_api_data or {}), "_teams_synced": True}
            league.save(update_fields=["raw_api_data", "updated_at"])
    c.report(45, "اكتملت المرحلة 2/3: حفظ الأندية والقمصان", f"✔ المرحلة 2: اكتملت أندية {len(leagues)} دوري")


def _phase_squads(p: TheSportsDBProvider, c: _Counter) -> None:
    """Stage 3: venue details & full squad photos per unsynced team with atomic commits & in-memory lookup."""
    teams = [
        t for t in Team.objects.exclude(thesportsdb_id__isnull=True).exclude(thesportsdb_id="").order_by("name")
        if not (t.raw_api_data or {}).get("_players_synced")
    ]
    existing_player_ids: set[str] = set(
        Player.objects.exclude(thesportsdb_id__isnull=True).exclude(thesportsdb_id="").values_list("thesportsdb_id", flat=True)
    )
    total = max(1, len(teams))

    for idx, team in enumerate(teams, start=1):
        c.report(
            45 + idx / total * 50,
            f"المرحلة 3/3: ملعب ولاعبو {team.name} ({idx}/{total}) · {_eta_label((total - idx) * 2)}",
            f"جلب ملعب ولاعبي {team.name} ({idx}/{total})",
        )
        venue_id = str((team.raw_api_data or {}).get("idVenue") or "")
        venue_data = (
            _safe(c, f"venue {team.name}", lambda v=venue_id: p.lookup_venue(v))
            if venue_id and not (team.venue and team.venue.thesportsdb_id)
            else None
        )
        players_data = _safe(c, f"players {team.name}", lambda t=team: p.fetch_players_by_team(t.thesportsdb_id))

        with transaction.atomic():
            if venue_data and (venue_data.get("venues") or []):
                venue, v_created = upsert_venue(venue_data["venues"][0])
                if venue:
                    team.venue = venue
                    team.save(update_fields=["venue", "updated_at"])
                    c.add(v_created)
            if players_data is not None:
                for dto in mapper.map_players(players_data):
                    existed = dto.external_id in existing_player_ids
                    player, pend = resolve_player(dto, team=team)
                    if pend or not player:
                        c.pending += 1
                        continue
                    existing_player_ids.add(dto.external_id)
                    c.add(not existed)
                    c.sample("لاعب (TheSportsDB)", player.name, f"{team.name} · صورة: {'✔' if (player.cutout_url or player.thumb) else '—'}")
                team.raw_api_data = {**(team.raw_api_data or {}), "_players_synced": True}
                team.save(update_fields=["raw_api_data", "updated_at"])
    c.report(95, "اكتملت المرحلة 3/3: حفظ الملاعب واللاعبين وصورهم", f"✔ المرحلة 3: اكتمل {len(teams)} نادٍ")


def _phase_tables_uncovered_only(p: TheSportsDBProvider, c: _Counter) -> None:
    """Optional Stage 4: ONLY for leagues NOT covered by Football-Data.org or ESPN."""
    leagues = list(_tsdb_leagues().filter(football_data_id__isnull=True, espn_id__isnull=True))
    for league in leagues:
        current = (league.raw_api_data or {}).get("strCurrentSeason", "")
        with transaction.atomic():
            res = _safe(c, f"table {league.name}", lambda lg=league, s=current: ingest_table(p, lg, s))
            if res:
                c.created, c.updated = c.created + res[0], c.updated + res[1]
                current = current or res[2]
            if current:
                ev = _safe(c, f"events {league.name}", lambda lg=league, s=current: ingest_events(p, lg, s))
                if ev:
                    c.created, c.updated = c.created + ev[0], c.updated + ev[1]


def run_full_sync(params: dict[str, Any] | None = None, on_progress: Progress = None) -> dict[str, Any]:
    """Run Stages 1-3 (Catalog: leagues, teams, venues, players & photos); Stage 4 only if requested."""
    provider, counter = TheSportsDBProvider(), _Counter(on_progress)
    _phase_leagues(provider, counter)
    _phase_teams(provider, counter)
    _phase_squads(provider, counter)
    if (params or {}).get("include_tables"):
        _phase_tables_uncovered_only(provider, counter)
    note = f" (تم تخطي {len(counter.skipped)} طلباً)" if counter.skipped else ""
    return {
        "created": counter.created,
        "updated": counter.updated,
        "pending": counter.pending,
        "description": (
            f"اكتمل كتالوج TheSportsDB (المراحل 1–3 بدون تكرار): "
            f"+{counter.created} جديد و ↻ {counter.updated} محدَّث.{note}"
        ),
        "samples": counter.samples,
    }
