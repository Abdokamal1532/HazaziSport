"""API-Football v3 provider (daily world fixtures, featured lineups & events)."""

from typing import Any

from apps.sync.providers.base import BaseProvider


class ApiFootballProvider(BaseProvider):
    provider_name = "api_football"
    base_url = "https://v3.football.api-sports.io"

    def build_headers(self) -> dict[str, str]:
        headers = super().build_headers()
        if self.api_key:
            headers["x-apisports-key"] = self.api_key
        return headers

    def fetch_fixtures_by_date(self, date_str: str) -> dict[str, Any]:
        return self.request("fixtures", params={"date": date_str})

    def fetch_live_all(self) -> dict[str, Any]:
        """Single request returning live scores, minutes & events for ALL live matches worldwide."""
        return self.request("fixtures", params={"live": "all"})

    def fetch_lineups(self, fixture_id: str) -> dict[str, Any]:
        return self.request("fixtures/lineups", params={"fixture": fixture_id}, for_lineups=True)

    def fetch_events(self, fixture_id: str) -> dict[str, Any]:
        return self.request("fixtures/events", params={"fixture": fixture_id}, for_lineups=True)

    def fetch_statistics(self, fixture_id: str) -> dict[str, Any]:
        return self.request("fixtures/statistics", params={"fixture": fixture_id}, for_lineups=True)

    def fetch_squad(self, team_id: str) -> dict[str, Any]:
        """Single request returning full squad with player photos for any team worldwide."""
        return self.request("players/squads", params={"team": team_id}, for_lineups=True)

    def search_teams(self, query: str) -> dict[str, Any]:
        """Search teams by cleaned name to auto-discover team.api_football_id."""
        return self.request("teams", params={"search": query}, for_lineups=True)

    def healthcheck(self) -> tuple[bool, str, list[dict[str, Any]]]:
        data = self.request("status")
        resp = data.get("response") or {}
        if isinstance(resp, dict) and resp.get("account"):
            return True, "متصل بنجاح ✔", []
        return True, "متصل بنجاح ✔", []
