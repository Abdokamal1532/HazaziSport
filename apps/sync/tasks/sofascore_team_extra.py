"""Extra Club Enrichment (Transfers In/Out, Competitions, Colors) + Top Players Pre-Enrich Batch."""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from django.conf import settings
from django.db import close_old_connections
from django.utils import timezone

from apps.players.models import Player
from apps.portal.player_enrich import maybe_enrich_player, player_needs_enrich
from apps.portal.players_service import format_market_value
from apps.sync.providers.base import ProviderError
from apps.sync.providers.sofascore import SofaScoreProvider
from apps.sync.tasks.sofascore_bootstrap import discover_tournaments_dynamic
from apps.teams.models import Team


def load_or_discover_tournaments(provider: SofaScoreProvider, emit: Callable[[str], None]) -> list[dict[str, Any]]:
    """Cache 278-category discovery list locally for 7 days so restarts never waste 278 requests."""
    c_path = Path(settings.BASE_DIR) / ".sofascore_tournaments_cache.json"
    if c_path.exists() and (time.time() - c_path.stat().st_mtime) < 7 * 86400:
        with suppress(Exception):
            data = json.loads(c_path.read_text(encoding="utf-8"))
            if isinstance(data, list) and len(data) > 500:
                emit(f"[DISCOVER] Loaded {len(data)} tournaments from 7-day local cache (0 HTTP requests!).")
                return data
    raw = discover_tournaments_dynamic(provider, max_categories=-1)
    if raw:
        with suppress(Exception):
            c_path.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
    return raw


def _parse_club_transfers(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for t in (rows or [])[:12]:
        ts = t.get("transferDateTimestamp") or 0
        d_str = datetime.fromtimestamp(ts, tz=UTC).strftime("%Y-%m-%d") if ts else ""
        pl = t.get("player") or {}
        fee = t.get("transferFee") or 0
        fee_txt = t.get("transferFeeDescription") or (format_market_value(fee) if fee else "حر / إعارة")
        out.append({
            "player_name": str(pl.get("name") or t.get("playerName") or "—")[:60],
            "from_team": str(t.get("fromTeamName") or (t.get("transferFrom") or {}).get("name") or "—")[:40],
            "to_team": str(t.get("toTeamName") or (t.get("transferTo") or {}).get("name") or "—")[:40],
            "date": d_str,
            "fee": str(fee_txt)[:28],
        })
    return out


def team_needs_extras(team: Team) -> bool:
    """Instant check whether a team still needs transfers/tournaments club_extras."""
    if not team.sofascore_id or not str(team.sofascore_id).isdigit():
        return False
    raw = team.raw_api_data if isinstance(team.raw_api_data, dict) else {}
    extras = raw.get("club_extras") if isinstance(raw.get("club_extras"), dict) else {}
    return not bool(extras.get("synced_at"))


def sync_team_extras_sofascore(provider: SofaScoreProvider, team: Team, *, force: bool = False) -> bool:
    """Fetch club transfers (in/out) & all participating tournaments and persist into team.raw_api_data."""
    if not force and not team_needs_extras(team):
        return False
    sid = str(team.sofascore_id or "")
    if not sid.isdigit():
        return False

    transfers_in: list[dict[str, Any]] = []
    transfers_out: list[dict[str, Any]] = []
    tournaments: list[dict[str, Any]] = []

    with suppress(ProviderError, Exception):
        tr_raw = provider.request(f"team/{sid}/transfers")
        transfers_in = _parse_club_transfers(tr_raw.get("transfersIn") or [])
        transfers_out = _parse_club_transfers(tr_raw.get("transfersOut") or [])

    with suppress(ProviderError, Exception):
        ut_raw = provider.request(f"team/{sid}/unique-tournaments")
        for u in (ut_raw.get("uniqueTournaments") or [])[:10]:
            uid = u.get("id")
            if uid:
                tournaments.append({
                    "id": int(uid),
                    "name": str(u.get("name") or "")[:80],
                    "logo_url": f"/dashboard/sync/sofa-img/unique-tournament/{uid}/",
                })

    raw = dict(team.raw_api_data) if isinstance(team.raw_api_data, dict) else {}
    raw["club_extras"] = {
        "synced_at": timezone.now().isoformat(),
        "transfers_in": transfers_in,
        "transfers_out": transfers_out,
        "tournaments": tournaments,
    }
    team.raw_api_data = raw
    team.save(update_fields=["raw_api_data", "updated_at"])
    return True


def enrich_top_players_batch(limit: int = 500, *, log: Callable[[str], None] | None = None) -> int:
    """Pre-enrich top N players by user_count with Match Log, Radar, Strengths, Transfers & National Stats."""
    if limit <= 0:
        return 0
    emit = log or (lambda msg: None)
    qs = (
        Player.objects.exclude(sofascore_id__isnull=True)
        .exclude(sofascore_id="")
        .order_by("-user_count", "-market_value", "id")[: limit * 2]
    )
    done = 0
    emit(f"\n[STARS] Starting deep enrich for top {limit} players (Match Log + Radar + Transfers + National)...")
    for p in qs:
        if done >= limit:
            break
        if not player_needs_enrich(p):
            continue
        close_old_connections()
        if maybe_enrich_player(p):
            done += 1
            emit(f"  [STAR {done}/{limit}] Enriched: {p.name} (Team: {p.team.name if p.team_id and p.team else 'N/A'})")
    emit(f"  [STARS DONE] Deep-enriched {done} top players.")
    return done
