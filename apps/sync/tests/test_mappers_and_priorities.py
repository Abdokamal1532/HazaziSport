"""Contract tests for provider mappers, status mapping, secret redaction, and priorities."""

import pytest

from apps.sync.mappers import api_football, football_data, sportmonks, thesportsdb
from apps.sync.mappings.statuses import UnknownStatusError, map_status
from apps.sync.priorities import can_write_field
from apps.sync.providers.base import sanitize_url


def test_status_mapping_and_unknown_code_raises() -> None:
    assert map_status("api_football", "1H") == "live"
    assert map_status("sportmonks", "HT") == "halftime"
    assert map_status("football_data", "FINISHED") == "finished"
    assert map_status("espn", "STATUS_POSTPONED") == "postponed"
    with pytest.raises(UnknownStatusError):
        map_status("sportmonks", "WEIRD_UNKNOWN_STATE")


def test_url_token_sanitization() -> None:
    raw = "https://api.sportmonks.com/v3/football/leagues?api_token=SECRET123&include=country"
    cleaned = sanitize_url(raw)
    assert "SECRET123" not in cleaned
    assert "api_token=***" in cleaned


def test_priority_write_policy() -> None:
    # Manual lock always wins
    assert can_write_field("major_matches", "football_data", "football_data", "home_score", ["home_score"], 2) is False
    # Higher priority (football_data) can overwrite lower (api_football)
    assert can_write_field("major_matches", "api_football", "football_data", "home_score", [], 1) is True
    # Lower priority (api_football) cannot overwrite higher (football_data) when non-empty
    assert can_write_field("major_matches", "football_data", "api_football", "home_score", [], 1) is False
    # Lower priority CAN fill empty field
    assert can_write_field("major_matches", "football_data", "api_football", "referee", [], "") is True


def test_sportmonks_fixture_contract_mapper() -> None:
    sample = {
        "data": [
            {
                "id": 191234,
                "league_id": 8,
                "starting_at": "2026-12-01 19:30:00",
                "state": {"developer_name": "INPLAY_1ST_HALF"},
                "participants": [
                    {"id": 10, "name": "Liverpool", "short_code": "LIV", "meta": {"location": "home"}},
                    {"id": 20, "name": "Arsenal", "short_code": "ARS", "meta": {"location": "away"}},
                ],
                "scores": [
                    {"description": "CURRENT", "score": {"goals": 2, "participant": "home"}},
                    {"description": "CURRENT", "score": {"goals": 1, "participant": "away"}},
                ],
            }
        ]
    }
    dtos = sportmonks.map_fixtures(sample)
    assert len(dtos) == 1
    assert dtos[0].status == "live"
    assert dtos[0].home_score == 2
    assert dtos[0].away_score == 1


def test_other_mappers_contracts() -> None:
    tsdb_teams = thesportsdb.map_teams({"teams": [{"idTeam": "133604", "strTeam": "Arsenal", "strCountry": "England"}]})
    assert tsdb_teams[0].country == "GB"

    fd_matches = football_data.map_matches(
        {"matches": [{"id": 55, "utcDate": "2026-12-01T20:00:00Z", "status": "TIMED", "homeTeam": {"id": 1, "name": "A"}, "awayTeam": {"id": 2, "name": "B"}}]},
        "PL",
    )
    assert fd_matches[0].status == "scheduled"

    af_events = api_football.map_events(
        {"response": [{"time": {"elapsed": 55}, "type": "subst", "detail": "Substitution 1", "team": {"id": 1}, "player": {"name": "Out"}, "assist": {"name": "In"}}]},
        "999",
    )
    assert af_events[0].minute == 55


@pytest.mark.django_db
def test_run_progress_partial_and_error_display(client) -> None:
    from django.contrib.auth import get_user_model
    from django.urls import reverse

    from apps.sync.models import SyncJob, SyncRun

    user = get_user_model().objects.create_superuser("syncadmin", "sync@test.local", "Pass12345!")
    client.force_login(user)
    job = SyncJob.objects.create(
        key="test_fd_fixtures", name_ar="جلب تجريبي", provider="football_data", task="fetch_fixtures"
    )
    run = SyncRun.objects.create(
        job=job,
        status=SyncRun.StatusChoices.RUNNING,
        progress_pct=65,
        current_step="جاري جلب مباريات PL...",
        error_text="خطأ اختباري واضح من المزوّد",
        summary_payload={"logs": ["[12:00:00] بدء الاختبار"], "samples": []},
    )
    assert run.remaining_pct == 35
    resp = client.get(reverse("sync:run_progress_partial", kwargs={"pk": run.pk}))
    assert resp.status_code == 200
    body = resp.content.decode("utf-8")
    assert "65%" in body
    assert "35%" in body
    assert "خطأ اختباري واضح من المزوّد" in body


@pytest.mark.django_db
def test_dynamic_seasons_and_lineup_subst_sync() -> None:
    from django.utils import timezone

    from apps.leagues.models import League
    from apps.matches.models import Lineup, LineupPlayer, Match
    from apps.sync.services.lineup_apply import apply_events_with_subst, apply_lineups
    from apps.sync.tasks.espn_tasks import _extract_espn_season_label
    from apps.sync.tasks.football_data_tasks import extract_fd_season_label
    from apps.teams.models import Team

    assert extract_fd_season_label({"season": {"startDate": "2026-08-14", "endDate": "2027-05-23"}}) == "2026/27"
    assert _extract_espn_season_label({"leagues": [{"season": {"displayName": "2026-27"}}]}) == "2026-27"

    lg = League.objects.create(name="Test League")
    h = Team.objects.create(name="Home FC", api_football_id="101")
    a = Team.objects.create(name="Away FC", api_football_id="102")
    m = Match.objects.create(league=lg, home_team=h, away_team=a, kickoff_at=timezone.now(), api_football_id="5555")

    apply_lineups(m, [{
        "team": {"id": 101, "name": "Home FC"},
        "formation": "4-3-3",
        "coach": {"name": "Coach A"},
        "startXI": [{"player": {"id": 1, "name": "Starter One", "number": 9, "pos": "F", "grid": "4:2"}}],
        "substitutes": [{"player": {"id": 2, "name": "Sub Two", "number": 19, "pos": "F", "grid": None}}],
    }])
    lu = Lineup.objects.get(match=m, team=h)
    assert lu.formation == "4-3-3"
    assert lu.players.count() == 2

    apply_events_with_subst(m, [{
        "time": {"elapsed": 67},
        "team": {"id": 101},
        "type": "subst",
        "detail": "Substitution 1",
        "player": {"name": "Starter One"},
        "assist": {"name": "Sub Two"},
    }])
    assert LineupPlayer.objects.get(lineup=lu, player__name="Starter One").subbed_out_minute == 67
    assert LineupPlayer.objects.get(lineup=lu, player__name="Sub Two").subbed_in_minute == 67


@pytest.mark.django_db
def test_espn_summary_and_player_avatar_url() -> None:
    from django.utils import timezone

    from apps.leagues.models import League
    from apps.matches.models import Lineup, Match, MatchEvent
    from apps.players.models import Player
    from apps.sync.services.espn_summary import apply_espn_summary
    from apps.teams.models import Team

    p_af = Player(name="AF Star", api_football_id="278")
    assert p_af.avatar_url == "https://media.api-sports.io/football/players/278.png"

    lg = League.objects.create(name="Saudi Pro League", espn_id="ksa.1")
    h = Team.objects.create(name="Al Hilal", espn_id="1001")
    a = Team.objects.create(name="Al Nassr", espn_id="1002")
    m = Match.objects.create(league=lg, home_team=h, away_team=a, kickoff_at=timezone.now(), espn_id="7001")

    res = apply_espn_summary(m, {
        "gameInfo": {
            "venue": {"fullName": "Kingdom Arena"},
            "officials": [{"displayName": "Ref One"}],
        },
        "rosters": [{
            "homeAway": "home",
            "formation": "4-3-3",
            "team": {"id": "1001"},
            "roster": [
                {"starter": True, "jersey": "1", "position": {"abbreviation": "GK"}, "athlete": {"id": "901", "displayName": "Bono"}},
                {"starter": False, "jersey": "19", "position": {"abbreviation": "FW"}, "athlete": {"id": "902", "displayName": "Sub Forward"}},
            ],
        }],
        "keyEvents": [
            {"id": "e1", "clock": {"displayValue": "23'"}, "type": {"text": "Goal"}, "team": {"id": "1001"}, "participants": [{"athlete": {"displayName": "Bono"}}]},
        ],
        "boxscore": {
            "teams": [
                {"statistics": [{"name": "possessionPct", "displayValue": "62%"}, {"name": "totalShots", "displayValue": "14"}]},
                {"statistics": [{"name": "possessionPct", "displayValue": "38%"}, {"name": "totalShots", "displayValue": "7"}]},
            ]
        },
    })
    m.refresh_from_db()
    assert res["lineups"] == 1 and res["events"] == 1 and res["stats"] == 1
    assert m.venue.name == "Kingdom Arena"
    assert m.referee == "Ref One"
    assert m.has_lineups is True
    assert Lineup.objects.filter(match=m, team=h).exists()
    assert MatchEvent.objects.filter(match=m).count() == 1
    assert len(m.stats) == 2 and m.stats[0]["home"] == "62%"


def test_verified_player_match_rejects_hockey_and_wrong_club() -> None:
    from datetime import date

    from apps.players.models import Player
    from apps.sync.dto import PlayerDTO
    from apps.sync.tasks.thesportsdb_players_enrich import is_verified_player_match
    from apps.teams.models import Team

    team = Team(name="Ham-Kam")
    player = Player(name="A. Andresen", team=team, nationality="NO", birth_date=date(2001, 5, 10))

    # Rejects Ice Hockey even with 100% name match
    hockey_dto = PlayerDTO(
        provider="thesportsdb", external_id="1", name="A. Andresen",
        raw_api_data={"strSport": "Ice Hockey", "strTeam": "Ham-Kam"},
    )
    assert is_verified_player_match(player, hockey_dto) is False

    # Rejects Soccer player at unrelated club with different DOB & nationality
    wrong_club = PlayerDTO(
        provider="thesportsdb", external_id="2", name="A. Andresen", nationality="BR", birth_date=date(1995, 1, 1),
        raw_api_data={"strSport": "Soccer", "strTeam": "Flamengo"},
    )
    assert is_verified_player_match(player, wrong_club) is False

    # Accepts verified Soccer + matching club
    valid_club = PlayerDTO(
        provider="thesportsdb", external_id="3", name="A. Andresen",
        raw_api_data={"strSport": "Soccer", "strTeam": "Ham-Kam FC"},
    )
    assert is_verified_player_match(player, valid_club) is True

    # Accepts verified Soccer + exact DOB even after transfer
    valid_dob = PlayerDTO(
        provider="thesportsdb", external_id="4", name="A. Andresen", birth_date=date(2001, 5, 10),
        raw_api_data={"strSport": "Soccer", "strTeam": "Rosenborg"},
    )
    assert is_verified_player_match(player, valid_dob) is True




