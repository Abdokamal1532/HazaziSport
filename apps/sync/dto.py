"""Unified Data Transfer Objects (DTOs) produced by all provider mappers."""

from dataclasses import dataclass, field
from datetime import date, datetime


@dataclass(slots=True)
class LeagueDTO:
    provider: str
    external_id: str
    name: str
    name_ar: str = ""
    country: str = ""
    league_type: str = "league"
    season_label: str = ""
    logo_url: str = ""
    flag_url: str = ""


@dataclass(slots=True)
class TeamDTO:
    provider: str
    external_id: str
    name: str
    name_ar: str = ""
    short_name: str = ""
    country: str = ""
    founded: int | None = None
    venue_name: str = ""
    coach_name: str = ""
    logo_url: str = ""
    banner_url: str = ""
    jersey_url: str = ""
    website: str = ""
    address: str = ""
    club_colors: str = ""


@dataclass(slots=True)
class PlayerDTO:
    provider: str
    external_id: str
    name: str
    team_external_id: str = ""
    name_ar: str = ""
    position: str = "MF"
    position_detail: str = ""
    shirt_number: int | None = None
    nationality: str = ""
    birth_date: date | None = None
    birth_location: str = ""
    preferred_foot: str = ""
    status: str = ""
    signing_fee: str = ""
    wage: str = ""
    agent: str = ""
    bio: str = ""
    height: str = ""
    weight: str = ""
    thumb: str = ""
    cutout_url: str = ""
    banner_url: str = ""
    social_links: dict[str, str] = field(default_factory=dict)
    raw_api_data: dict[str, object] = field(default_factory=dict)


@dataclass(slots=True)
class MatchDTO:
    provider: str
    external_id: str
    league_external_id: str
    home_team: TeamDTO
    away_team: TeamDTO
    kickoff_at: datetime
    status: str = "scheduled"
    minute: int | None = None
    home_score: int | None = None
    away_score: int | None = None
    round_name: str = ""
    referee: str = ""
    venue_name: str = ""


@dataclass(slots=True)
class StandingDTO:
    provider: str
    league_external_id: str
    season_label: str
    team_external_id: str
    team_name: str
    rank: int
    played: int
    won: int
    drawn: int
    lost: int
    goals_for: int
    goals_against: int
    points: int
    form: str = ""


@dataclass(slots=True)
class LineupDTO:
    provider: str
    match_external_id: str
    team_external_id: str
    formation: str = ""
    coach_name: str = ""
    players: list[dict] = field(default_factory=list)


@dataclass(slots=True)
class EventDTO:
    provider: str
    match_external_id: str
    source_event_key: str
    minute: int
    event_type: str
    team_external_id: str
    extra_minute: int | None = None
    player_name: str = ""
    related_player_name: str = ""
    detail: str = ""
