"""ESPN Public Soccer provider (Arab leagues: Saudi Pro, Egyptian PL, etc.)."""

from typing import Any

from apps.sync.providers.base import BaseProvider


class ESPNProvider(BaseProvider):
    provider_name = "espn"
    base_url = "https://site.api.espn.com/apis/site/v2/sports/soccer"

    @property
    def is_configured(self) -> bool:
        return True  # Public endpoint, no API key required

    def fetch_scoreboard(self, league_slug: str = "ksa.1") -> dict[str, Any]:
        return self.request(f"{league_slug}/scoreboard")

    def fetch_summary(self, league_slug: str, event_id: str) -> dict[str, Any]:
        """Free public match summary: rosters/lineups, boxscore stats, keyEvents, venue & officials."""
        return self.request(f"{league_slug}/summary", params={"event": event_id})

    def fetch_team_roster(self, league_slug: str, team_id: str) -> dict[str, Any]:
        """Free public team roster with player headshots, jerseys & positions in 1 single request."""
        return self.request(f"{league_slug}/teams/{team_id}/roster")

    def fetch_league_teams(self, league_slug: str) -> dict[str, Any]:
        """Free public list of all teams in a league (for auto-discovering team.espn_id)."""
        return self.request(f"{league_slug}/teams")

    def healthcheck(self) -> tuple[bool, str, list[dict[str, Any]]]:
        data = self.request("ksa.1/scoreboard")
        ok = "events" in data or "leagues" in data
        return ok, ("متصل بنجاح (عام) ✔" if ok else "استجابة غير متوقعة"), []
