"""Unified ID Mapping resolver for Teams, Players, and Matches (Sections 8 & 3.5)."""

from datetime import timedelta

from django.db import transaction

from apps.leagues.models import League
from apps.matches.models import Match
from apps.players.models import Player
from apps.sync.dto import MatchDTO, PlayerDTO, TeamDTO
from apps.sync.matching.similarity import MATCH_THRESHOLD, PENDING_THRESHOLD, name_similarity
from apps.sync.models import PendingMapping
from apps.teams.models import Team, Venue

EXT_FIELD_BY_PROVIDER: dict[str, str] = {
    "api_football": "api_football_id",
    "thesportsdb": "thesportsdb_id",
    "football_data": "football_data_id",
    "espn": "espn_id",
    "sportmonks": "sportmonks_id",
}


def _enrich_team_fields(team: Team, dto: TeamDTO) -> None:
    """Fill missing image URLs and rich metadata on an existing Team without overwriting manual data."""
    dirty: list[str] = []
    for attr in ("logo_url", "banner_url", "jersey_url", "website", "address", "club_colors", "coach_name"):
        val = getattr(dto, attr, "")
        if val and not getattr(team, attr, ""):
            setattr(team, attr, val)
            dirty.append(attr)
    if dto.founded and not team.founded:
        team.founded = dto.founded
        dirty.append("founded")
    if dirty:
        dirty.append("updated_at")
        team.save(update_fields=dirty)


@transaction.atomic
def resolve_team(dto: TeamDTO) -> tuple[Team | None, PendingMapping | None]:
    """Resolve TeamDTO: external ID -> >=85% + same country -> 70..85% PendingMapping -> <70% create."""
    ext_field = EXT_FIELD_BY_PROVIDER[dto.provider]
    existing = Team.objects.filter(**{ext_field: dto.external_id}).first()
    if existing:
        _enrich_team_fields(existing, dto)
        return existing, None

    qs = Team.objects.all()
    if dto.country:
        qs = qs.filter(country__iexact=dto.country)

    scored = sorted(
        ((name_similarity(dto.name, t.name), t) for t in qs),
        key=lambda item: item[0],
        reverse=True,
    )
    best_score, best_team = scored[0] if scored else (0.0, None)

    if best_team and best_score >= MATCH_THRESHOLD:
        setattr(best_team, ext_field, dto.external_id)
        best_team.save(update_fields=[ext_field, "updated_at"])
        _enrich_team_fields(best_team, dto)
        return best_team, None

    if best_team and best_score >= PENDING_THRESHOLD:
        candidates = [{"id": t.pk, "name": str(t), "score": round(sc, 1)} for sc, t in scored[:3]]
        pending, _ = PendingMapping.objects.update_or_create(
            entity_type="team",
            provider=dto.provider,
            external_id=dto.external_id,
            defaults={
                "payload": {"name": dto.name, "country": dto.country, "short_name": dto.short_name},
                "candidates": candidates,
                "best_score": round(best_score, 1),
                "status": PendingMapping.StatusChoices.PENDING,
            },
        )
        return None, pending

    created = Team.objects.create(
        name=dto.name,
        name_ar=dto.name_ar,
        short_name=dto.short_name or dto.name[:3].upper(),
        country=dto.country,
        logo_url=dto.logo_url,
        banner_url=dto.banner_url,
        jersey_url=dto.jersey_url,
        website=dto.website,
        address=dto.address,
        club_colors=dto.club_colors,
        founded=dto.founded,
        coach_name=dto.coach_name,
        source=dto.provider,
        **{ext_field: dto.external_id},
    )
    return created, None


def _enrich_player_fields(player: Player, dto: PlayerDTO) -> None:
    """Fill missing structured fields & merge raw_api_data verbatim on an existing Player."""
    dirty: list[str] = []
    for attr in (
        "position_detail", "birth_location", "preferred_foot", "status",
        "signing_fee", "wage", "agent", "bio", "height", "weight",
        "thumb", "cutout_url", "banner_url",
    ):
        val = getattr(dto, attr, "")
        if val and not getattr(player, attr, ""):
            setattr(player, attr, val)
            dirty.append(attr)
    if dto.shirt_number and not player.shirt_number:
        player.shirt_number = dto.shirt_number
        dirty.append("shirt_number")
    if dto.social_links:
        merged_social = {**(player.social_links or {}), **dto.social_links}
        if merged_social != (player.social_links or {}):
            player.social_links = merged_social
            dirty.append("social_links")
    if dto.raw_api_data:
        merged_raw = {**(player.raw_api_data or {}), **dto.raw_api_data}
        if merged_raw != (player.raw_api_data or {}):
            player.raw_api_data = merged_raw
            dirty.append("raw_api_data")
    if dirty:
        dirty.append("updated_at")
        player.save(update_fields=dirty)


@transaction.atomic
def resolve_player(dto: PlayerDTO, team: Team) -> tuple[Player | None, PendingMapping | None]:
    """Resolve PlayerDTO within the same team: external ID -> >=85% + dob/nat/shirt -> Pending -> create."""
    ext_field = EXT_FIELD_BY_PROVIDER[dto.provider]
    existing = Player.objects.filter(**{ext_field: dto.external_id}).first()
    if existing:
        _enrich_player_fields(existing, dto)
        return existing, None

    team_players = list(Player.objects.filter(team=team))
    scored: list[tuple[float, Player]] = []
    for p in team_players:
        sim = name_similarity(dto.name, p.name)
        secondary_ok = (
            (dto.birth_date and p.birth_date == dto.birth_date)
            or (dto.nationality and p.nationality.upper() == dto.nationality.upper())
            or (dto.shirt_number and p.shirt_number == dto.shirt_number)
        )
        if secondary_ok:
            scored.append((sim, p))
        elif sim >= PENDING_THRESHOLD:
            scored.append((min(sim, 82.0), p))

    scored.sort(key=lambda item: item[0], reverse=True)
    best_score, best_player = scored[0] if scored else (0.0, None)

    if best_player and best_score >= MATCH_THRESHOLD:
        setattr(best_player, ext_field, dto.external_id)
        best_player.save(update_fields=[ext_field, "updated_at"])
        _enrich_player_fields(best_player, dto)
        return best_player, None

    if best_player and best_score >= PENDING_THRESHOLD:
        candidates = [{"id": p.pk, "name": str(p), "score": round(sc, 1)} for sc, p in scored[:3]]
        pending, _ = PendingMapping.objects.update_or_create(
            entity_type="player",
            provider=dto.provider,
            external_id=dto.external_id,
            defaults={
                "payload": {"name": dto.name, "team_id": team.pk, "nationality": dto.nationality},
                "candidates": candidates,
                "best_score": round(best_score, 1),
                "status": PendingMapping.StatusChoices.PENDING,
            },
        )
        return None, pending

    created = Player.objects.create(
        name=dto.name, name_ar=dto.name_ar, team=team, position=dto.position,
        position_detail=dto.position_detail, shirt_number=dto.shirt_number,
        nationality=dto.nationality, birth_date=dto.birth_date,
        birth_location=dto.birth_location, preferred_foot=dto.preferred_foot,
        status=dto.status, signing_fee=dto.signing_fee, wage=dto.wage, agent=dto.agent,
        bio=dto.bio, height=dto.height, weight=dto.weight, thumb=dto.thumb,
        cutout_url=dto.cutout_url, banner_url=dto.banner_url,
        social_links=dto.social_links, raw_api_data=dto.raw_api_data,
        source=dto.provider, **{ext_field: dto.external_id},
    )
    return created, None


def _fill_match_meta(match: Match, dto: MatchDTO) -> None:
    dirty: list[str] = []
    if dto.venue_name and not match.venue_id:
        venue, _ = Venue.objects.get_or_create(name=dto.venue_name[:160])
        match.venue = venue
        dirty.append("venue")
    if dto.referee and not match.referee:
        match.referee = dto.referee[:140]
        dirty.append("referee")
    if dirty:
        dirty.append("updated_at")
        match.save(update_fields=dirty)


@transaction.atomic
def resolve_match(dto: MatchDTO, league: League) -> tuple[Match | None, PendingMapping | None]:
    """Resolve MatchDTO: external ID -> same league + matched teams + kickoff ±6h -> create."""
    ext_field = EXT_FIELD_BY_PROVIDER[dto.provider]
    existing = Match.objects.filter(**{ext_field: dto.external_id}).first()
    if existing:
        _fill_match_meta(existing, dto)
        return existing, None

    home, home_pending = resolve_team(dto.home_team)
    away, away_pending = resolve_team(dto.away_team)
    if not home or not away:
        pending, _ = PendingMapping.objects.update_or_create(
            entity_type="match",
            provider=dto.provider,
            external_id=dto.external_id,
            defaults={
                "payload": {"home": dto.home_team.name, "away": dto.away_team.name, "kickoff": dto.kickoff_at.isoformat()},
                "candidates": [],
                "best_score": 75.0,
                "status": PendingMapping.StatusChoices.PENDING,
            },
        )
        return None, pending

    window_start = dto.kickoff_at - timedelta(hours=6)
    window_end = dto.kickoff_at + timedelta(hours=6)
    matched = Match.objects.filter(
        league=league,
        home_team=home,
        away_team=away,
        kickoff_at__range=(window_start, window_end),
    ).first()
    if matched:
        setattr(matched, ext_field, dto.external_id)
        matched.save(update_fields=[ext_field, "updated_at"])
        return matched, None

    venue = Venue.objects.get_or_create(name=dto.venue_name[:160])[0] if dto.venue_name else None
    created = Match.objects.create(
        league=league, home_team=home, away_team=away, kickoff_at=dto.kickoff_at,
        status=dto.status, minute=dto.minute, home_score=dto.home_score,
        away_score=dto.away_score, round=dto.round_name, referee=dto.referee[:140],
        venue=venue, source=dto.provider, **{ext_field: dto.external_id},
    )
    return created, None
