"""Unit tests for the streamlined SofaScore + LiveScore sync architecture."""

from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from apps.leagues.models import League
from apps.leagues.models.league import classify_league_category
from apps.matches.models import Lineup, LineupChange, LineupPlayer, Match, MatchEvent
from apps.sync.models import SyncJob, SyncRun
from apps.sync.providers import PROVIDER_REGISTRY
from apps.sync.providers.base import sanitize_url
from apps.sync.providers.livescore import LiveScoreProvider
from apps.sync.services.sofascore_apply import (
    apply_sofascore_incidents,
    apply_sofascore_lineups,
    apply_sofascore_statistics,
)
from apps.sync.tasks import TASK_REGISTRY
from apps.teams.models import Team


def test_only_sofascore_and_livescore_registered() -> None:
    assert set(PROVIDER_REGISTRY.keys()) == {"sofascore", "livescore"}
    assert {prov for prov, _ in TASK_REGISTRY} == {"sofascore", "livescore"}


def test_sanitize_url_masks_secrets() -> None:
    url = "https://api.example.com/v1?api_token=secret123&apikey=abc&key=xyz&ok=1"
    cleaned = sanitize_url(url)
    assert "secret123" not in cleaned
    assert "abc" not in cleaned
    assert "xyz" not in cleaned
    assert "ok=1" in cleaned


def test_classify_league_category_buckets() -> None:
    assert classify_league_category("Premier League") == League.CategoryChoices.FIRST_TIER
    assert classify_league_category("Championship") == League.CategoryChoices.SECOND_TIER
    assert classify_league_category("UEFA Champions League") == League.CategoryChoices.CONTINENTAL
    assert classify_league_category("FA Cup") == League.CategoryChoices.CUP
    assert classify_league_category("Premier League U21") == League.CategoryChoices.YOUTH
    assert classify_league_category("Women's Super League") == League.CategoryChoices.WOMEN


def test_livescore_parse_live_events() -> None:
    raw = {
        "Stages": [
            {
                "Snm": "Premier League",
                "Events": [
                    {"T1": [{"Nm": "Arsenal"}], "T2": [{"Nm": "Chelsea"}], "Eps": "67'", "Tr1": "2", "Tr2": "1"},
                    {"T1": [{"Nm": "Real Madrid"}], "T2": [{"Nm": "Barcelona"}], "Eps": "HT", "Tr1": "1", "Tr2": "0"},
                    {"T1": [{"Nm": "Al Ahly"}], "T2": [{"Nm": "Zamalek"}], "Eps": "FT", "Tr1": "3", "Tr2": "1"},
                ],
            }
        ]
    }
    parsed = LiveScoreProvider.parse_live_events(raw)
    assert len(parsed) == 3
    assert parsed[0]["status"] == "live" and parsed[0]["minute"] == 67 and parsed[0]["home_score"] == 2
    assert parsed[1]["status"] == "halftime" and parsed[1]["minute"] == 45
    assert parsed[2]["status"] == "finished" and parsed[2]["minute"] == 90


@pytest.mark.django_db
def test_sofascore_apply_lineups_incidents_and_stats() -> None:
    league = League.objects.create(name="Premier League", country="GB")
    home = Team.objects.create(name="Arsenal", country="GB")
    away = Team.objects.create(name="Chelsea", country="GB")
    match = Match.objects.create(
        league=league,
        home_team=home,
        away_team=away,
        kickoff_at=timezone.now() - timedelta(minutes=60),
        status=Match.StatusChoices.LIVE,
    )

    lineup_payload = {
        "confirmed": True,
        "home": {
            "formation": "4-3-3",
            "players": [
                {"player": {"id": 101, "name": "David Raya", "position": "G"}, "shirtNumber": 22, "substitute": False, "statistics": {"rating": 7.4}},
                {"player": {"id": 102, "name": "Bukayo Saka", "position": "F"}, "shirtNumber": 7, "substitute": False, "statistics": {"rating": 8.6}},
                {"player": {"id": 103, "name": "Leandro Trossard", "position": "F"}, "shirtNumber": 19, "substitute": True},
            ],
        },
        "away": {"formation": "4-2-3-1", "players": []},
    }
    assert apply_sofascore_lineups(match, lineup_payload) == 1
    match.refresh_from_db()
    assert match.has_lineups is True
    lu = Lineup.objects.get(match=match, team=home)
    assert lu.formation == "4-3-3"
    saka_lp = LineupPlayer.objects.get(lineup=lu, player__name="Bukayo Saka")
    assert saka_lp.rating == pytest.approx(8.6)

    inc_payload = {
        "incidents": [
            {"incidentType": "goal", "time": 24, "isHome": True, "incidentClass": "regular", "player": {"id": 102, "name": "Bukayo Saka"}},
            {"incidentType": "card", "time": 55, "isHome": False, "incidentClass": "yellow", "player": {"id": 201, "name": "Moises Caicedo"}},
            {"incidentType": "substitution", "time": 70, "isHome": True, "playerOut": {"id": 102, "name": "Bukayo Saka"}, "playerIn": {"id": 103, "name": "Leandro Trossard"}},
            {"incidentType": "varDecision", "time": 75, "isHome": True, "incidentClass": "goalAwarded"},
        ]
    }
    assert apply_sofascore_incidents(match, inc_payload) == 4
    assert MatchEvent.objects.filter(match=match).count() == 4
    assert LineupChange.objects.filter(match=match, team=home, minute=70).exists()
    saka_lp.refresh_from_db()
    assert saka_lp.subbed_out_minute == 70

    stats_payload = {
        "statistics": [
            {
                "period": "ALL",
                "groups": [
                    {
                        "statisticsItems": [
                            {"key": "ballPossession", "home": "58%", "away": "42%"},
                            {"key": "expectedGoals", "home": "1.95", "away": "0.84"},
                        ]
                    }
                ],
            }
        ]
    }
    assert apply_sofascore_statistics(match, stats_payload) == 1
    match.refresh_from_db()
    assert len(match.stats) == 2
    assert "ALL" in match.period_stats


@pytest.mark.django_db
def test_run_progress_partial_view(client) -> None:
    user = get_user_model().objects.create_superuser("sync_admin", "a@b.com", "Pass@2026!")
    client.force_login(user)
    job = SyncJob.objects.create(key="livescore_live_60s", name_ar="تحديث LiveScore", provider="livescore", task="live_60s", interval_seconds=60)
    run = SyncRun.objects.create(
        job=job,
        status=SyncRun.StatusChoices.RUNNING,
        progress_pct=65,
        current_step="جاري التحديث...",
        error_text="",
    )
    resp = client.get(reverse("sync:run_progress_partial", args=[run.pk]))
    assert resp.status_code == 200
    body = resp.content.decode()
    assert "65%" in body and "35%" in body
