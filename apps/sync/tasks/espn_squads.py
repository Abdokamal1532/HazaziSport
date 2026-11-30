"""Ultra-fast ESPN Public World Teams & Full Squads sync (22 Arab & World leagues, 0 daily cap, bulk DB writes)."""

from collections.abc import Callable
from datetime import date
from typing import Any

from django.db import transaction
from django.utils import timezone

from apps.core.utils.names import normalize_name
from apps.leagues.models import League
from apps.players.models import Player
from apps.sync.mappings.positions import map_country_iso, map_position
from apps.sync.matching.similarity import name_similarity
from apps.sync.providers.base import ProviderError
from apps.sync.providers.espn import ESPNProvider
from apps.teams.models import Team
from apps.teams.services.squad_enrich import clean_club_name

ESPN_WORLD_LEAGUES: list[tuple[str, str, str, str]] = [
    ("ksa.1", "Saudi Pro League", "دوري روشن السعودي", "SA"), ("egy.1", "Egyptian Premier League", "الدوري المصري الممتاز", "EG"),
    ("eng.1", "Premier League", "الدوري الإنجليزي الممتاز", "GB"), ("eng.2", "Championship", "دوري البطولة الإنجليزية", "GB"),
    ("esp.1", "La Liga", "الدوري الإسباني", "ES"), ("esp.2", "La Liga 2", "الدوري الإسباني الدرجة الثانية", "ES"),
    ("ita.1", "Serie A", "الدوري الإيطالي", "IT"), ("ita.2", "Serie B", "الدوري الإيطالي الدرجة الثانية", "IT"),
    ("ger.1", "Bundesliga", "الدوري الألماني", "DE"), ("ger.2", "2. Bundesliga", "الدوري الألماني الدرجة الثانية", "DE"),
    ("fra.1", "Ligue 1", "الدوري الفرنسي", "FR"), ("fra.2", "Ligue 2", "الدوري الفرنسي الدرجة الثانية", "FR"),
    ("ned.1", "Eredivisie", "الدوري الهولندي", "NL"), ("por.1", "Primeira Liga", "الدوري البرتغالي", "PT"),
    ("tur.1", "Turkish Super Lig", "الدوري التركي الممتاز", "TR"), ("bel.1", "Belgian Pro League", "الدوري البلجيكي الممتاز", "BE"),
    ("sco.1", "Scottish Premiership", "الدوري الإسكتلندي الممتاز", "GB"), ("bra.1", "Brasileirao Serie A", "الدوري البرازيلي", "BR"),
    ("arg.1", "Argentine Liga Profesional", "الدوري الأرجنتيني", "AR"), ("mex.1", "Liga MX", "الدوري المكسيكي", "MX"),
    ("usa.1", "MLS", "الدوري الأمريكي MLS", "US"), ("uefa.champions", "UEFA Champions League", "دوري أبطال أوروبا", "EU"),
]


def _parse_dob(raw: Any) -> date | None:
    if not raw:
        return None
    try:
        return date.fromisoformat(str(raw)[:10])
    except ValueError:
        return None


def _upsert_espn_team(
    tm: dict[str, Any], country: str, by_espn: dict[str, Team], all_teams: list[Team]
) -> tuple[Team, bool]:
    ext_id = str(tm.get("id") or "")
    name = (tm.get("displayName") or tm.get("name") or "").strip()
    short = (tm.get("abbreviation") or name[:3]).upper()[:12]
    logos = tm.get("logos") or []
    logo_url = (logos[0].get("href") or "") if logos else ""
    color_hex = f"#{tm['color']}" if tm.get("color") else ""

    team = by_espn.get(ext_id) if ext_id else None
    if not team:
        target = clean_club_name(name)
        best, best_sc = None, 0.0
        for cand in all_teams:
            if country and cand.country and cand.country.upper() != country.upper() and country != "EU":
                continue
            sc = max(name_similarity(name, cand.name), name_similarity(target, clean_club_name(cand.name)))
            if sc > best_sc:
                best_sc, best = sc, cand
        if best and best_sc >= 82.0:
            team = best

    if team:
        dirty: list[str] = []
        if ext_id and not team.espn_id and ext_id not in by_espn:
            team.espn_id = ext_id
            by_espn[ext_id] = team
            dirty.append("espn_id")
        if logo_url and not team.logo_url:
            team.logo_url = logo_url[:300]
            dirty.append("logo_url")
        if color_hex and not team.colors:
            team.colors = [color_hex]
            dirty.append("colors")
        if dirty:
            dirty.append("updated_at")
            team.save(update_fields=dirty)
        return team, False

    use_ext = ext_id if ext_id and ext_id not in by_espn else None
    created = Team.objects.create(
        name=name[:160],
        short_name=short,
        country=country,
        logo_url=logo_url[:300],
        colors=[color_hex] if color_hex else [],
        source="espn",
        espn_id=use_ext,
    )
    if use_ext:
        by_espn[use_ext] = created
    all_teams.append(created)
    return created, True


def _sync_team_roster(
    team: Team, athletes: list[dict[str, Any]], taken_p_ids: set[str]
) -> tuple[int, int]:
    now = timezone.now()
    existing = list(team.players.all())
    by_espn = {p.espn_id: p for p in existing if p.espn_id}
    to_update: dict[int, Player] = {}
    to_create: list[Player] = []

    for ath in athletes:
        p_name = (ath.get("displayName") or ath.get("fullName") or "").strip()
        if not p_name:
            continue
        p_ext = str(ath.get("id") or "")
        headshot = (ath.get("headshot") or {}).get("href") or ""
        jersey = str(ath.get("jersey") or "")
        shirt = int(jersey) if jersey.isdigit() else None
        pos_raw = (ath.get("position") or {}).get("abbreviation") or ""
        nat = map_country_iso(str(ath.get("citizenship") or ""))
        dob = _parse_dob(ath.get("dateOfBirth"))
        height = str(ath.get("displayHeight") or "")[:24]
        weight = str(ath.get("displayWeight") or "")[:24]

        player = by_espn.get(p_ext) if p_ext else None
        if not player:
            best, best_sc = None, 0.0
            for cand in existing:
                sc = name_similarity(p_name, cand.name)
                if sc > best_sc:
                    best_sc, best = sc, cand
            if best and best_sc >= 80.0:
                player = best

        if player:
            dirty = False
            for attr, val in (
                ("thumb", headshot[:300]), ("shirt_number", shirt), ("position_detail", pos_raw[:80]),
                ("height", height), ("weight", weight), ("birth_date", dob), ("nationality", nat),
            ):
                if val and not getattr(player, attr):
                    setattr(player, attr, val)
                    dirty = True
            if p_ext and not player.espn_id and p_ext not in taken_p_ids:
                player.espn_id = p_ext
                taken_p_ids.add(p_ext)
                dirty = True
            if dirty:
                player.updated_at = now
                to_update[player.pk] = player
        else:
            use_ext = p_ext if p_ext and p_ext not in taken_p_ids else None
            if use_ext:
                taken_p_ids.add(use_ext)
            to_create.append(
                Player(
                    name=p_name[:160], normalized_name=normalize_name(p_name), team=team,
                    position=map_position(pos_raw), position_detail=pos_raw[:80],
                    shirt_number=shirt, nationality=nat, birth_date=dob,
                    height=height, weight=weight, thumb=headshot[:300],
                    source="espn", espn_id=use_ext,
                )
            )

    if to_create:
        Player.objects.bulk_create(to_create, ignore_conflicts=True, batch_size=250)
    if to_update:
        Player.objects.bulk_update(
            list(to_update.values()),
            ["thumb", "shirt_number", "position_detail", "height", "weight", "birth_date", "nationality", "espn_id", "updated_at"],
            batch_size=250,
        )
    return len(to_create), len(to_update)


def run_fetch_all_teams_and_players(
    params: dict[str, Any] | None = None,
    on_progress: Callable[..., None] | None = None,
) -> dict[str, Any]:
    """Fast free sync of ALL teams & full rosters across 22 Arab & World leagues via ESPN Public API."""
    provider = ESPNProvider()
    provider.max_retries = 1
    provider.timeout_seconds = 8.0

    all_teams = list(Team.objects.all())
    by_espn: dict[str, Team] = {t.espn_id: t for t in all_teams if t.espn_id}
    taken_p_ids: set[str] = set(
        Player.objects.exclude(espn_id__isnull=True).exclude(espn_id="").values_list("espn_id", flat=True)
    )
    created_t, updated_t, created_p, updated_p = 0, 0, 0, 0
    samples: list[dict[str, str]] = []
    total = len(ESPN_WORLD_LEAGUES)

    for idx, (slug, en, ar, country) in enumerate(ESPN_WORLD_LEAGUES, start=1):
        if on_progress:
            on_progress(
                int((idx - 0.6) / total * 95), f"جاري جلب فرق ولاعبي {ar} ({idx}/{total})...",
                f"GET /{slug}/teams ({ar})", created_t + created_p, updated_t + updated_p,
            )
        League.objects.get_or_create(
            espn_id=slug, defaults={"name": en, "name_ar": ar, "country": country, "source": "espn"}
        )
        try:
            raw = provider.fetch_league_teams(slug)
        except ProviderError:
            continue
        leagues_data = ((raw.get("sports") or [{}])[0]).get("leagues") or []
        entries = (leagues_data[0].get("teams") or []) if leagues_data else []
        lg_teams_n, lg_players_n = 0, 0

        for entry in entries:
            tm = entry.get("team") or {}
            tm_ext = str(tm.get("id") or "")
            if not tm_ext:
                continue
            try:
                athletes = provider.fetch_team_roster(slug, tm_ext).get("athletes") or []
            except ProviderError:
                athletes = []
            with transaction.atomic():
                team, is_new = _upsert_espn_team(tm, country, by_espn, all_teams)
                created_t, updated_t = (created_t + 1, updated_t) if is_new else (created_t, updated_t + 1)
                c_p, u_p = _sync_team_roster(team, athletes, taken_p_ids)
                created_p, updated_p = created_p + c_p, updated_p + u_p
                lg_teams_n += 1
                lg_players_n += len(athletes)
                if len(samples) < 25:
                    samples.append({
                        "type": f"فريق + قائمة ({slug})",
                        "title": team.name,
                        "meta": f"{ar} · 👥 {len(athletes)} لاعب · شعار: {'✔' if team.logo_url else '—'}",
                    })
        if on_progress:
            on_progress(
                int(idx / total * 96), f"اكتمل {ar}: {lg_teams_n} فريق و {lg_players_n} لاعب ({idx}/{total})",
                f"✔ {ar}: {lg_teams_n} فريق + {lg_players_n} لاعب", created_t + created_p, updated_t + updated_p,
            )

    return {
        "created": created_t + created_p,
        "updated": updated_t + updated_p,
        "pending": 0,
        "description": (
            f"تم جلب وتحديث كل فرق ولاعبي 22 دوري عربي وعالمي من ESPN: "
            f"{created_t + updated_t} فريق و {created_p + updated_p} لاعب (جديد + محدّث)!"
        ),
        "samples": samples,
    }
