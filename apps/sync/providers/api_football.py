"""API-Football v3 provider with automatic multi-key rotation (API_FOOTBALL_KEYS=k1,k2,...)."""

import threading
from typing import Any

from django.conf import settings
from django.utils import timezone

from apps.sync.providers.base import BaseProvider, ProviderError

_KEY_LOCK = threading.Lock()
_EXHAUSTED_KEYS_BY_DAY: dict[str, str] = {}


def get_api_football_keys() -> list[str]:
    """Return deduplicated list of configured API-Football keys (API_FOOTBALL_KEYS + API_FOOTBALL_KEY)."""
    cfg = settings.SPORTS_PROVIDERS.get("api_football", {})
    raw_keys: list[str] = list(cfg.get("api_keys") or [])
    single = str(cfg.get("api_key") or "").strip()
    if single and single not in raw_keys:
        raw_keys.insert(0, single)
    return [k.strip() for k in raw_keys if k and k.strip()]


class ApiFootballProvider(BaseProvider):
    provider_name = "api_football"
    base_url = "https://v3.football.api-sports.io"

    def __init__(self) -> None:
        super().__init__()
        self._keys = get_api_football_keys()
        self._active_key = self._pick_next_key()

    @property
    def is_configured(self) -> bool:
        return bool(self._keys)

    def _today_str(self) -> str:
        return timezone.now().strftime("%Y-%m-%d")

    def _pick_next_key(self) -> str:
        today = self._today_str()
        with _KEY_LOCK:
            for k in self._keys:
                if _EXHAUSTED_KEYS_BY_DAY.get(k) != today:
                    return k
        return self._keys[0] if self._keys else ""

    def _mark_key_exhausted(self, key: str) -> None:
        if not key:
            return
        with _KEY_LOCK:
            _EXHAUSTED_KEYS_BY_DAY[key] = self._today_str()

    def build_headers(self) -> dict[str, str]:
        headers = super().build_headers()
        key = self._active_key or self.api_key
        if key:
            headers["x-apisports-key"] = key
        return headers

    def request(
        self,
        path: str,
        params: dict[str, Any] | None = None,
        for_lineups: bool = False,
    ) -> dict[str, Any]:
        """Rotate across all configured API_FOOTBALL_KEYS automatically on 429 or daily limit errors."""
        attempts = max(1, len(self._keys))
        last_exc: ProviderError | None = None
        for _ in range(attempts):
            self._active_key = self._pick_next_key()
            try:
                data = super().request(path, params=params, for_lineups=for_lineups)
            except ProviderError as exc:
                last_exc = exc
                if exc.code in ("rate_limited", "forbidden", "invalid_key") and len(self._keys) > 1:
                    self._mark_key_exhausted(self._active_key)
                    continue
                raise

            # API-Football returns HTTP 200 with {"errors": {"requests": "You have reached..."}} when limit hit
            errors = data.get("errors")
            err_txt = str(errors).lower() if errors else ""
            if "request limit" in err_txt or "rate limit" in err_txt or "too many requests" in err_txt:
                self._mark_key_exhausted(self._active_key)
                if len(self._keys) > 1 and self._pick_next_key() != self._active_key:
                    continue
                raise ProviderError("rate_limited", "انتهى الرصيد اليومي لمفاتيح API-Football.", str(errors))
            return data

        if last_exc:
            raise last_exc
        raise ProviderError("rate_limited", "انتهى الرصيد اليومي لجميع مفاتيح API-Football.")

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
        n_keys = len(self._keys)
        suffix = f" ({n_keys} مفاتيح بالتدوير التلقائي)" if n_keys > 1 else ""
        if isinstance(resp, dict) and resp.get("account"):
            return True, f"متصل بنجاح ✔{suffix}", []
        return True, f"متصل بنجاح ✔{suffix}", []
