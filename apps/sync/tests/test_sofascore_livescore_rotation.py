"""Unit tests for SofaScore applier, LiveScore parser, and API-Football multi-key rotation."""

import pytest
from django.utils import timezone

from apps.leagues.models import League
from apps.matches.models import Lineup, LineupPlayer, Match, MatchEvent
from apps.sync.providers import api_football as af_mod
from apps.sync.providers.livescore import LiveScoreProvider
from apps.sync.services.sofascore_apply import (
    apply_sofascore_incidents,
    apply_sofascore_lineups,
    apply_sofascore_statistics,
)
from apps.teams.models import Team


@pytest.mark.django_db
def test_sofascore_lineups_incidents_and_statistics() -> None:
    lg = League.objects.create(name="Serie A")
    h = Team.objects.create(name="US Sassuolo Calcio")
    a = Team.objects.create(name="AC Milan")
    m = Match.objects.create(league=lg, home_team=h, away_team=a, kickoff_at=timezone.now())

    lu_count = apply_sofascore_lineups(m, {
        "confirmed": True,
        "home": {
            "formation": "4-3-3",
            "players": [
                {"player": {"name": "Keeper One", "position": "G"}, "shirtNumber": 1, "substitute": False},
                {"player": {"name": "Striker Nine", "position": "F"}, "shirtNumber": 9, "substitute": False},
                {"player": {"name": "Bench Ten", "position": "F"}, "shirtNumber": 10, "substitute": True},
            ],
        },
        "away": {"formation": "4-2-3-1", "players": []},
    })
    assert lu_count == 1
    assert Lineup.objects.filter(match=m, team=h, formation="4-3-3").exists()

    inc_count = apply_sofascore_incidents(m, {
        "incidents": [
            {"incidentType": "goal", "incidentClass": "regular", "time": 24, "isHome": True, "player": {"name": "Striker Nine"}, "assist1": {"name": "Keeper One"}},
            {"incidentType": "substitution", "time": 65, "isHome": True, "playerOut": {"name": "Striker Nine"}, "playerIn": {"name": "Bench Ten"}},
        ]
    })
    assert inc_count == 2
    assert MatchEvent.objects.filter(match=m, type=MatchEvent.EventType.GOAL).count() == 1
    assert LineupPlayer.objects.get(lineup__match=m, player__name="Striker Nine").subbed_out_minute == 65
    assert LineupPlayer.objects.get(lineup__match=m, player__name="Bench Ten").subbed_in_minute == 65

    st_count = apply_sofascore_statistics(m, {
        "statistics": [{
            "period": "ALL",
            "groups": [{"statisticsItems": [{"key": "ballPossession", "home": "54%", "away": "46%"}]}],
        }]
    })
    m.refresh_from_db()
    assert st_count == 1
    assert m.stats == [{"label": "الاستحواذ (%)", "home": "54%", "away": "46%"}]


def test_livescore_parse_live_events() -> None:
    parsed = LiveScoreProvider.parse_live_events({
        "Stages": [{
            "Events": [
                {"T1": [{"Nm": "Al Hilal"}], "T2": [{"Nm": "Al Nassr"}], "Tr1": "2", "Tr2": "1", "Eps": "67'"},
                {"T1": [{"Nm": "Real Madrid"}], "T2": [{"Nm": "Barcelona"}], "Tr1": "1", "Tr2": "1", "Eps": "HT"},
            ]
        }]
    })
    assert len(parsed) == 2
    assert parsed[0] == {"home": "Al Hilal", "away": "Al Nassr", "home_score": 2, "away_score": 1, "status": "live", "minute": 67}
    assert parsed[1]["status"] == "halftime" and parsed[1]["minute"] == 45


def test_api_football_multi_key_rotation(monkeypatch, settings) -> None:
    af_mod._EXHAUSTED_KEYS_BY_DAY.clear()
    settings.SPORTS_PROVIDERS["api_football"] = {"api_key": "key_one", "api_keys": ["key_one", "key_two"]}
    used_keys: list[str] = []

    def fake_super_request(self, path, params=None, for_lineups=False):
        used_keys.append(self._active_key)
        if self._active_key == "key_one":
            return {"errors": {"requests": "You have reached the request limit for the day"}}
        return {"response": [{"fixture": {"id": 99}}]}

    monkeypatch.setattr(af_mod.BaseProvider, "request", fake_super_request)
    provider = af_mod.ApiFootballProvider()
    data = provider.fetch_live_all()
    assert used_keys == ["key_one", "key_two"]
    assert data["response"][0]["fixture"]["id"] == 99
    af_mod._EXHAUSTED_KEYS_BY_DAY.clear()
