"""Tests for calm full catalog sync (cups + venues + players + checkpoints) & on-demand enrich."""

from datetime import timedelta
from unittest.mock import patch

import pytest
from django.core.cache import cache
from django.utils import timezone

from apps.leagues.models import League
from apps.matches.models import Match
from apps.players.models import Player
from apps.portal.on_demand import maybe_enrich_match, maybe_enrich_team
from apps.sync.tasks.sofascore_catalog import run_full_catalog_sync
from apps.teams.models import Team, Venue


class _FakeCupProvider:
    """Mock SofaScoreProvider returning 1 Knockout Cup with 0 standings & 1 match."""

    def __init__(self, **kwargs):
        self.calls: list[str] = []

    def fetch_categories(self):
        return {"categories": [{"id": 10, "name": "Egypt", "alpha2": "EG", "priority": 10}]}

    def fetch_category_tournaments(self, cat_id):
        return {
            "groups": [
                {
                    "uniqueTournaments": [
                        {
                            "id": 999,
                            "name": "Egypt Cup",
                            "slug": "egypt-cup",
                            "category": {"alpha2": "EG", "name": "Egypt"},
                            "translations": {"ar": "كأس مصر"},
                        }
                    ]
                }
            ]
        }

    def fetch_default_tournaments(self, country_code="EG"):
        return {"uniqueTournaments": []}

    def fetch_live_events(self):
        return {"events": []}

    def fetch_scheduled_events(self, date_str):
        return {"events": []}

    def fetch_tournament_seasons(self, ut_id):
        return {"seasons": [{"id": 555, "year": "25/26", "name": "2025/2026"}]}

    def fetch_standings(self, ut_id, season_id):
        # Knockout cups have 0 standings!
        return {"standings": []}

    def fetch_season_events_last(self, ut_id, season_id, page=0):
        if page > 0:
            return {"events": [], "hasNextPage": False}
        return {
            "events": [
                {
                    "id": 777001,
                    "startTimestamp": int(timezone.now().timestamp()) - 7200,
                    "status": {"type": "finished"},
                    "homeScore": {"current": 2},
                    "awayScore": {"current": 1},
                    "homeTeam": {"id": 1001, "name": "Al Ahly", "shortName": "AHL"},
                    "awayTeam": {"id": 1002, "name": "Zamalek", "shortName": "ZAM"},
                }
            ],
            "hasNextPage": False,
        }

    def fetch_season_events_next(self, ut_id, season_id, page=0):
        return {"events": [], "hasNextPage": False}

    def fetch_team(self, tm_id):
        self.calls.append(f"team:{tm_id}")
        return {
            "team": {
                "id": tm_id,
                "name": "Al Ahly" if tm_id == 1001 else "Zamalek",
                "nameCode": "AHL" if tm_id == 1001 else "ZAM",
                "country": {"alpha2": "EG"},
                "foundationDateTimestamp": -1979510400,
                "teamColors": {"primary": "#d00000", "secondary": "#ffffff"},
                "manager": {"id": 88, "name": "Marcel Koller"},
                "venue": {
                    "id": 3001 + tm_id,
                    "stadium": {"name": f"Cairo Stadium {tm_id}", "capacity": 75000},
                    "city": {"name": "Cairo"},
                    "country": {"alpha2": "EG"},
                    "venueCoordinates": {"latitude": 30.0691, "longitude": 31.3123},
                },
            }
        }

    def fetch_team_players(self, tm_id):
        self.calls.append(f"players:{tm_id}")
        return {
            "players": [
                {
                    "player": {
                        "id": int(tm_id) * 10 + 1,
                        "name": f"Star Player {tm_id}",
                        "shortName": f"S. Player {tm_id}",
                        "position": "F",
                        "positionsDetailed": ["ST", "RW"],
                        "jerseyNumber": "10",
                        "height": 182,
                        "preferredFoot": "Right",
                        "country": {"alpha2": "EG"},
                        "proposedMarketValueRaw": {"value": 3500000, "currency": "EUR"},
                        "injury": {"reason": "Hamstring", "status": "out"},
                    }
                }
            ]
        }


@pytest.mark.django_db
def test_full_catalog_sync_knockout_cup_venues_players_and_checkpoint():
    """Knockout cup with 0 standings still extracts teams, full venues, players & checkpoints."""
    with patch("apps.sync.tasks.sofascore_catalog.SofaScoreProvider", _FakeCupProvider):
        stats1 = run_full_catalog_sync(force=False, delay_range=(0.0, 0.0))

    assert stats1["leagues_done"] == 1
    assert League.objects.filter(sofascore_id="999", last_synced_at__isnull=False).exists()
    assert Venue.objects.filter(capacity=75000, city="Cairo", latitude=30.0691).count() == 2
    assert Team.objects.filter(sofascore_id="1001", coach_name="Marcel Koller", venue__isnull=False).exists()
    assert Player.objects.filter(name="Star Player 1001", market_value=3500000, injury_reason="Hamstring").exists()

    # Second run without --force skips the already-checkpointed league
    with patch("apps.sync.tasks.sofascore_catalog.SofaScoreProvider", _FakeCupProvider):
        stats2 = run_full_catalog_sync(force=False, delay_range=(0.0, 0.0))
    assert stats2["skipped_leagues"] == 1
    assert stats2["leagues_done"] == 0
    assert stats2["teams_synced"] == 0


@pytest.mark.django_db
def test_on_demand_match_enrich_and_cache_lock():
    """Finished match without lineups/stats triggers sync once; cache lock blocks duplicates."""
    cache.clear()
    lg = League.objects.create(name="Cup", slug="cup-od")
    h = Team.objects.create(name="Home FC", sofascore_id="501")
    a = Team.objects.create(name="Away FC", sofascore_id="502")
    finished_m = Match.objects.create(
        league=lg,
        home_team=h,
        away_team=a,
        kickoff_at=timezone.now() - timedelta(hours=3),
        status=Match.StatusChoices.FINISHED,
        sofascore_id="888001",
    )
    future_m = Match.objects.create(
        league=lg,
        home_team=h,
        away_team=a,
        kickoff_at=timezone.now() + timedelta(days=3),
        status=Match.StatusChoices.SCHEDULED,
        sofascore_id="888002",
    )

    with patch("apps.portal.on_demand.sync_match_from_sofascore", return_value={"lineups": 1}) as mock_sync:
        assert maybe_enrich_match(future_m) is False
        assert maybe_enrich_match(finished_m) is True
        # Second call immediately hits cache lock and does NOT call API again
        assert maybe_enrich_match(finished_m) is False
        mock_sync.assert_called_once()


@pytest.mark.django_db
def test_on_demand_team_enrich_and_cache_lock():
    """Team missing venue/coach/players is enriched once & stamped with last_synced_at."""
    cache.clear()
    team = Team.objects.create(name="Al Ahly", sofascore_id="1001", country="EG")

    with patch("apps.portal.on_demand.SofaScoreProvider", _FakeCupProvider):
        assert maybe_enrich_team(team, current_player_count=0) is True
        assert maybe_enrich_team(team, current_player_count=0) is False

    team.refresh_from_db()
    assert team.venue is not None
    assert team.coach_name == "Marcel Koller"
    assert team.last_synced_at is not None
    assert Player.objects.filter(team=team).count() == 1
