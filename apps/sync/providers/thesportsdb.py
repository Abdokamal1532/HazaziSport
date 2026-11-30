"""TheSportsDB v1 provider (clubs, crests, venues, players, tables & fixtures — 30 req/min free tier)."""

import threading
import time
from typing import Any

from apps.sync.providers.base import BaseProvider


class TheSportsDBProvider(BaseProvider):
    provider_name = "thesportsdb"
    base_url = "https://www.thesportsdb.com/api/v1/json"
    max_retries = 2
    rate_limit_wait_seconds = 15
    _last_tsdb_call: float = 0.0
    _rate_lock = threading.Lock()

    def _get(self, endpoint: str, **params: Any) -> dict[str, Any]:
        """Thread-safe 2.1s rate limiter (<= 30 req/min) preventing concurrent 429 bursts."""
        with TheSportsDBProvider._rate_lock:
            elapsed = time.monotonic() - TheSportsDBProvider._last_tsdb_call
            if TheSportsDBProvider._last_tsdb_call > 0 and elapsed < 2.1:
                time.sleep(2.1 - elapsed)
            TheSportsDBProvider._last_tsdb_call = time.monotonic()
        return self.request(f"{self.api_key or '123'}/{endpoint}", params=params)

    def fetch_countries(self) -> dict[str, Any]:
        return self._get("all_countries.php")

    def fetch_all_leagues(self) -> dict[str, Any]:
        return self._get("all_leagues.php")

    def fetch_leagues_by_country(self, country: str, sport: str = "Soccer") -> dict[str, Any]:
        return self._get("search_all_leagues.php", c=country, s=sport)

    def lookup_league(self, league_id: str) -> dict[str, Any]:
        return self._get("lookupleague.php", id=league_id)

    def lookup_team(self, team_id: str) -> dict[str, Any]:
        return self._get("lookupteam.php", id=team_id)

    def fetch_teams_by_league(self, league_name: str) -> dict[str, Any]:
        return self._get("search_all_teams.php", l=league_name)

    def fetch_teams_by_country(self, country: str, sport: str = "Soccer") -> dict[str, Any]:
        return self._get("search_all_teams.php", s=sport, c=country)

    def fetch_players_by_team(self, team_external_id: str) -> dict[str, Any]:
        return self._get("lookup_all_players.php", id=team_external_id)

    def search_player(self, player_name: str) -> dict[str, Any]:
        return self._get("searchplayers.php", p=player_name)

    def lookup_player(self, player_id: str) -> dict[str, Any]:
        return self._get("lookupplayer.php", id=player_id)

    def lookup_venue(self, venue_id: str) -> dict[str, Any]:
        return self._get("lookupvenue.php", id=venue_id)

    def lookup_table(self, league_id: str, season: str = "") -> dict[str, Any]:
        extra = {"s": season} if season else {}
        return self._get("lookuptable.php", l=league_id, **extra)

    def fetch_events_season(self, league_id: str, season: str) -> dict[str, Any]:
        return self._get("eventsseason.php", id=league_id, s=season)

    def lookup_honours(self, player_id: str) -> dict[str, Any]:
        return self._get("lookuphonours.php", id=player_id)

    def lookup_former_teams(self, player_id: str) -> dict[str, Any]:
        return self._get("lookupformerteams.php", id=player_id)

    def lookup_milestones(self, player_id: str) -> dict[str, Any]:
        return self._get("lookupmilestones.php", id=player_id)

    def lookup_contracts(self, player_id: str) -> dict[str, Any]:
        return self._get("lookupcontracts.php", id=player_id)

    def healthcheck(self) -> tuple[bool, str, list[dict[str, Any]]]:
        data = self._get("all_sports.php")
        ok = bool(data.get("sports"))
        return ok, ("متصل بنجاح (V1 · 30 طلب/دقيقة) ✔" if ok else "لم تُرجع بيانات"), []
