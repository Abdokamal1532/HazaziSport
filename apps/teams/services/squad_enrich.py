"""Fast 1-request squad & headshot enrichment with clean_club_name & automatic ESPN/API-Football ID discovery."""

import re

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.core.utils.names import normalize_name
from apps.matches.models import Match
from apps.players.models import Player
from apps.sync.mappings.positions import map_position
from apps.sync.matching.similarity import name_similarity
from apps.sync.providers.api_football import ApiFootballProvider
from apps.sync.providers.base import ProviderError
from apps.sync.providers.espn import ESPNProvider
from apps.sync.quota import QuotaExceededError
from apps.teams.models import Team

ISO_TO_ESPN_SLUG: dict[str, str] = {
    "GB": "eng.1", "ES": "esp.1", "IT": "ita.1", "DE": "ger.1", "FR": "fra.1",
    "SA": "ksa.1", "EG": "egy.1", "NL": "ned.1", "PT": "por.1", "BR": "bra.1",
    "US": "usa.1", "EU": "uefa.champions",
}

CLUB_NOISE_RE = re.compile(
    r"(?:^|\s)(?:1\.|\.1|FSV|FC|SC|SV|VfB|VfL|TSG|RB|AC|AS|CF|CD|UD|SS|US|RC|OGC|OSC|SSC|AFC)(?=\s|$)",
    re.IGNORECASE,
)


def clean_club_name(name: str) -> str:
    """Strip common European/German prefixes/suffixes: '1. FSV Mainz 05' -> 'Mainz 05'."""
    cleaned = CLUB_NOISE_RE.sub(" ", name or "")
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .-")
    return cleaned or (name or "").strip()


def _match_player(name: str, ext_id: str, by_ext: dict[str, Player], existing: list[Player]) -> Player | None:
    if ext_id and ext_id in by_ext:
        return by_ext[ext_id]
    best, best_score = None, 0.0
    for p in existing:
        sc = name_similarity(name, p.name)
        if sc > best_score:
            best_score, best = sc, p
    return best if best_score >= 78.0 else None


def _bulk_apply_squad(
    team: Team,
    rows: list[tuple[str, str, str, int | None, str]],
    source: str,
    ext_field: str,
) -> tuple[int, int]:
    """Match & bulk_create/bulk_update normalized squad rows: (name, ext_id, photo_url, shirt, pos_raw)."""
    now = timezone.now()
    existing_list = list(team.players.all())
    by_ext = {getattr(p, ext_field): p for p in existing_list if getattr(p, ext_field)}
    taken_ids = set(
        Player.objects.exclude(**{f"{ext_field}__isnull": True})
        .exclude(**{ext_field: ""})
        .values_list(ext_field, flat=True)
    )
    to_update: dict[int, Player] = {}
    to_create: list[Player] = []

    for p_name, p_ext, photo, shirt, pos_raw in rows:
        if not p_name:
            continue
        player = _match_player(p_name, p_ext, by_ext, existing_list)
        if player:
            dirty = False
            if photo and not player.thumb:
                player.thumb = photo[:300]
                dirty = True
            if shirt and not player.shirt_number:
                player.shirt_number = shirt
                dirty = True
            if p_ext and not getattr(player, ext_field) and p_ext not in taken_ids:
                setattr(player, ext_field, p_ext)
                taken_ids.add(p_ext)
                dirty = True
            if dirty:
                player.updated_at = now
                to_update[player.pk] = player
        else:
            use_ext = p_ext if p_ext and p_ext not in taken_ids else None
            if use_ext:
                taken_ids.add(use_ext)
            to_create.append(
                Player(
                    name=p_name[:160], normalized_name=normalize_name(p_name),
                    team=team, position=map_position(pos_raw), position_detail=pos_raw[:80],
                    shirt_number=shirt, thumb=photo[:300], source=source, **{ext_field: use_ext},
                )
            )

    with transaction.atomic():
        if to_create:
            Player.objects.bulk_create(to_create, ignore_conflicts=True, batch_size=250)
        if to_update:
            Player.objects.bulk_update(
                list(to_update.values()), ["thumb", "shirt_number", ext_field, "updated_at"], batch_size=250
            )
    return len(to_create), len(to_update)


def _discover_espn_team_id(provider: ESPNProvider, team: Team, slug: str) -> str:
    try:
        raw = provider.fetch_league_teams(slug)
    except (ProviderError, QuotaExceededError):
        return ""
    leagues = ((raw.get("sports") or [{}])[0]).get("leagues") or []
    entries = (leagues[0].get("teams") or []) if leagues else []
    target = clean_club_name(team.name)
    best_id, best_score = "", 0.0
    for entry in entries:
        tm = entry.get("team") or {}
        cand = clean_club_name(tm.get("displayName") or tm.get("name") or "")
        sc = max(name_similarity(target, cand), name_similarity(team.name, tm.get("displayName") or ""))
        if sc > best_score:
            best_score, best_id = sc, str(tm.get("id") or "")
    if best_id and best_score >= 72.0:
        if not Team.objects.filter(espn_id=best_id).exclude(pk=team.pk).exists():
            team.espn_id = best_id
            team.save(update_fields=["espn_id", "updated_at"])
        return best_id
    return ""


def enrich_from_espn_roster(team: Team) -> tuple[int, int]:
    """Step 1 (Free, ~1s): Auto-discover espn_id if missing, then pull full roster & headshots in 1 request."""
    slug = (
        Match.objects.filter(Q(home_team=team) | Q(away_team=team))
        .exclude(league__espn_id__isnull=True)
        .exclude(league__espn_id="")
        .values_list("league__espn_id", flat=True)
        .first()
        or ISO_TO_ESPN_SLUG.get((team.country or "").upper(), "")
    )
    if not slug:
        return 0, 0

    provider = ESPNProvider()
    provider.max_retries = 1
    provider.timeout_seconds = 6.0
    espn_id = team.espn_id or _discover_espn_team_id(provider, team, slug)
    if not espn_id:
        return 0, 0
    try:
        athletes = provider.fetch_team_roster(slug, espn_id).get("athletes") or []
    except (ProviderError, QuotaExceededError):
        return 0, 0
    if not athletes:
        return 0, 0

    rows = [
        (
            (a.get("displayName") or a.get("fullName") or "").strip(),
            str(a.get("id") or ""),
            (a.get("headshot") or {}).get("href") or "",
            int(str(a.get("jersey"))) if str(a.get("jersey") or "").isdigit() else None,
            (a.get("position") or {}).get("abbreviation") or "",
        )
        for a in athletes
    ]
    return _bulk_apply_squad(team, rows, source="espn", ext_field="espn_id")


def _discover_af_team_id(provider: ApiFootballProvider, team: Team) -> str:
    query = clean_club_name(team.name)
    if len(query) < 3:
        return ""
    try:
        raw = provider.search_teams(query)
    except (ProviderError, QuotaExceededError):
        return ""
    best_id, best_score = "", 0.0
    for item in raw.get("response") or []:
        tm = item.get("team") or {}
        cand = clean_club_name(tm.get("name") or "")
        sc = max(name_similarity(query, cand), name_similarity(team.name, tm.get("name") or ""))
        if sc > best_score:
            best_score, best_id = sc, str(tm.get("id") or "")
    if best_id and best_score >= 72.0:
        if not Team.objects.filter(api_football_id=best_id).exclude(pk=team.pk).exists():
            team.api_football_id = best_id
            team.save(update_fields=["api_football_id", "updated_at"])
        return best_id
    return ""


def enrich_from_api_football_squad(team: Team) -> tuple[int, int]:
    """Step 2: Auto-discover api_football_id if missing, then fetch full squad & photos in 1 request."""
    has_missing = (
        not team.players.exists()
        or team.players.filter(cutout_url="", thumb="").exists()
        or team.players.filter(shirt_number__isnull=True).exists()
    )
    if not has_missing:
        return 0, 0

    provider = ApiFootballProvider()
    provider.max_retries = 1
    provider.timeout_seconds = 6.0
    af_id = team.api_football_id or _discover_af_team_id(provider, team)
    if not af_id:
        return 0, 0
    try:
        resp = provider.fetch_squad(af_id).get("response") or []
    except (ProviderError, QuotaExceededError):
        return 0, 0
    squad = (resp[0].get("players") or []) if resp else []
    if not squad:
        return 0, 0

    rows = [
        (
            (it.get("name") or "").strip(),
            str(it.get("id") or ""),
            (it.get("photo") or "").strip(),
            it.get("number") if isinstance(it.get("number"), int) else None,
            it.get("position") or "",
        )
        for it in squad
    ]
    return _bulk_apply_squad(team, rows, source="api_football", ext_field="api_football_id")
