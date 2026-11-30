"""Sportmonks Football API v3 provider (Header Auth, includes, batch, plan coverage)."""

from typing import Any

from apps.sync.providers.base import BaseProvider


class SportmonksProvider(BaseProvider):
    provider_name = "sportmonks"
    base_url = "https://api.sportmonks.com/v3/football"

    def build_headers(self) -> dict[str, str]:
        headers = super().build_headers()
        if self.api_key:
            headers["Authorization"] = self.api_key
        return headers

    def fetch_leagues(self) -> dict[str, Any]:
        """Returns only leagues included in the active Sportmonks subscription."""
        return self.request("leagues", entity="leagues")

    def fetch_fixtures_by_date(self, date_str: str, includes: str = "participants;scores;state") -> dict[str, Any]:
        return self.request(f"fixtures/date/{date_str}", params={"include": includes}, entity="fixtures")

    def fetch_fixtures_multi(self, fixture_ids: list[str], includes: str = "participants;scores;state;events;lineups") -> dict[str, Any]:
        joined = ",".join(fixture_ids)
        return self.request(f"fixtures/multi/{joined}", params={"include": includes}, entity="fixtures")

    def fetch_standings_by_season(self, season_id: str) -> dict[str, Any]:
        return self.request(f"standings/seasons/{season_id}", params={"include": "participant"}, entity="standings")

    def search_teams(self, query: str) -> dict[str, Any]:
        return self.request(f"teams/search/{query}", entity="teams")

    def healthcheck(self) -> tuple[bool, str, list[dict[str, Any]]]:
        """Verify token via GET /leagues and return discovered plan coverage."""
        data = self.fetch_leagues()
        raw_leagues = data.get("data") or []
        coverage = [
            {
                "external_league_id": str(item.get("id", "")),
                "league_name": item.get("name", ""),
                "country": str(item.get("country_id", "")),
            }
            for item in raw_leagues
            if item.get("id")
        ]
        return True, f"متصل بنجاح · {len(coverage)} دوري ضمن تغطية الخطة ✔", coverage
