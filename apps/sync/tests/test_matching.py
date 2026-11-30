"""Unit tests for Unified ID Mapping (Al Ahly EG vs SA, Mohamed Salah, Match ±6h)."""

from datetime import UTC, date, datetime, timedelta

import pytest

from apps.leagues.models import League
from apps.matches.models import Match
from apps.players.models import Player
from apps.sync.dto import MatchDTO, PlayerDTO, TeamDTO
from apps.sync.matching.resolver import resolve_match, resolve_player, resolve_team
from apps.teams.models import Team


@pytest.mark.django_db
def test_al_ahly_egypt_vs_saudi_do_not_collide() -> None:
    ahly_eg = Team.objects.create(name="Al Ahly SC", country="EG", thesportsdb_id="ts-eg")
    ahly_sa = Team.objects.create(name="Al Ahli", country="SA", thesportsdb_id="ts-sa")

    # Incoming Egyptian variant should link to Egyptian Ahly ONLY
    resolved, pending = resolve_team(TeamDTO("api_football", "af-1", "Al-Ahly SC", country="EG"))
    assert pending is None
    assert resolved.pk == ahly_eg.pk
    assert resolved.api_football_id == "af-1"

    # Incoming Saudi variant should link to Saudi Ahli ONLY
    resolved_sa, pending_sa = resolve_team(TeamDTO("sportmonks", "sm-2", "Al Ahli", country="SA"))
    assert pending_sa is None
    assert resolved_sa.pk == ahly_sa.pk
    assert resolved_sa.sportmonks_id == "sm-2"


@pytest.mark.django_db
def test_al_ahly_cairo_pending_or_matched_without_duplicate() -> None:
    Team.objects.create(name="Al Ahly SC", country="EG", thesportsdb_id="ts-eg-2")
    team, pending = resolve_team(TeamDTO("espn", "espn-99", "Al Ahly Cairo", country="EG"))
    assert (team is not None) or (pending is not None)
    assert Team.objects.filter(country="EG").count() == 1


@pytest.mark.django_db
def test_player_matching_same_team_mohamed_salah() -> None:
    liv = Team.objects.create(name="Liverpool FC", country="GB")
    salah = Player.objects.create(
        name="Mohamed Salah", team=liv, nationality="EG", shirt_number=11, birth_date=date(1992, 6, 15)
    )
    resolved, pending = resolve_player(
        PlayerDTO("sportmonks", "sm-salah", "Mohamed Salah", nationality="EG", shirt_number=11),
        team=liv,
    )
    assert pending is None
    assert resolved.pk == salah.pk
    assert resolved.sportmonks_id == "sm-salah"


@pytest.mark.django_db
def test_match_matching_within_6_hour_window() -> None:
    lg = League.objects.create(name="Premier League", country="GB")
    liv = Team.objects.create(name="Liverpool", country="GB", football_data_id="fd-liv")
    mci = Team.objects.create(name="Manchester City", country="GB", football_data_id="fd-mci")
    ko = datetime(2026, 12, 1, 18, 0, tzinfo=UTC)
    existing = Match.objects.create(league=lg, home_team=liv, away_team=mci, kickoff_at=ko, football_data_id="fd-m1")

    dto = MatchDTO(
        provider="sportmonks",
        external_id="sm-m1",
        league_external_id="8",
        home_team=TeamDTO("sportmonks", "sm-liv", "Liverpool", country="GB"),
        away_team=TeamDTO("sportmonks", "sm-mci", "Manchester City", country="GB"),
        kickoff_at=ko + timedelta(hours=2),
    )
    resolved, pending = resolve_match(dto, lg)
    assert pending is None
    assert resolved.pk == existing.pk
    assert resolved.sportmonks_id == "sm-m1"
