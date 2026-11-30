"""Football-Data.org provider (12 major competitions: fixtures & standings)."""

from typing import Any

from apps.sync.providers.base import BaseProvider


class FootballDataProvider(BaseProvider):
    provider_name = "football_data"
    base_url = "https://api.football-data.org/v4"
    max_retries = 4
    rate_limit_wait_seconds = 61

    def build_headers(self) -> dict[str, str]:
        headers = super().build_headers()
        if self.api_key:
            headers["X-Auth-Token"] = self.api_key
        return headers

    def fetch_matches(self, competition_code: str, date_from: str = "", date_to: str = "") -> dict[str, Any]:
        params = {}
        if date_from:
            params["dateFrom"] = date_from
        if date_to:
            params["dateTo"] = date_to
        return self.request(f"competitions/{competition_code}/matches", params=params)

    def fetch_standings(self, competition_code: str) -> dict[str, Any]:
        return self.request(f"competitions/{competition_code}/standings")

    def fetch_teams(self, competition_code: str) -> dict[str, Any]:
        return self.request(f"competitions/{competition_code}/teams")

    def healthcheck(self) -> tuple[bool, str, list[dict[str, Any]]]:
        data = self.request("competitions")
        comps = data.get("competitions", [])
        return True, f"متصل بنجاح · {len(comps)} بطولة متاحة ✔", []
