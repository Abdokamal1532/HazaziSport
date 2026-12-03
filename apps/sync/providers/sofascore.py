"""SofaScore Public Football provider (all 11 endpoints + img.sofascore.com local image caching)."""

import random
import threading
import time
from contextlib import suppress
from pathlib import Path
from typing import Any

import httpx
from django.conf import settings
from django.db import close_old_connections

from apps.sync.providers.base import BaseProvider, ProviderError, sanitize_url
from apps.sync.quota import record_usage

try:
    from curl_cffi import requests as cffi_requests
except ImportError:  # pragma: no cover
    cffi_requests = None

SOFASCORE_HEADERS = {
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9,ar;q=0.8",
    "Origin": "https://www.sofascore.com",
    "Referer": "https://www.sofascore.com/",
    "Sec-Fetch-Dest": "empty",
    "Sec-Fetch-Mode": "cors",
    "Sec-Fetch-Site": "same-origin",
}
_HTTPX_UA_LIST = (
    "Mozilla/5.0 (Linux; Android 13; SM-S918B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.6 Safari/605.1.15",
)
ALLOWED_IMG_KINDS = {"team", "player", "manager", "unique-tournament"}
_SOFA_PACE_LOCK = threading.Lock()
_LAST_SOFA_REQ = 0.0
SOFA_DELAY_RANGE = (1.1, 2.1)
_IMPERSONATE_PROFILES = ("chrome", "chrome124", "edge101", "safari17_0")


def cache_sofascore_image(kind: str, ext_id: str | int) -> Path | None:
    """Download an image once from img.sofascore.com into media/sofascore/ and return its local Path."""
    if kind not in ALLOWED_IMG_KINDS or not ext_id:
        return None
    cache_dir = Path(settings.MEDIA_ROOT) / "sofascore"
    cache_dir.mkdir(parents=True, exist_ok=True)
    target = cache_dir / f"{kind}_{ext_id}.png"
    if target.exists() and target.stat().st_size > 200:
        return target
    url = f"https://img.sofascore.com/api/v1/{kind}/{ext_id}/image"
    with suppress(Exception):
        resp = httpx.get(url, timeout=8.0, follow_redirects=True)
        if resp.status_code == 200 and len(resp.content) > 200:
            target.write_bytes(resp.content)
            return target
    return None


class SofaScoreProvider(BaseProvider):
    provider_name = "sofascore"
    base_url = "https://www.sofascore.com/api/v1"
    timeout_seconds = 12.0
    max_retries = 1

    def __init__(
        self,
        *,
        calm_mode: bool = False,
        delay_range: tuple[float, float] | None = None,
        cooldown_every: int = 50,
        cooldown_seconds: float = 60.0,
        ban_wait_seconds: float = 300.0,
        on_wait: Any = None,
    ) -> None:
        super().__init__()
        self._session = cffi_requests.Session(impersonate="chrome") if cffi_requests is not None else None
        self._httpx_client = None if self._session is not None else httpx.Client(
            timeout=self.timeout_seconds,
            headers={**SOFASCORE_HEADERS, "User-Agent": _HTTPX_UA_LIST[0]},
            follow_redirects=True,
        )
        self._warmed = False
        self.calm_mode = calm_mode
        self.delay_range = delay_range or ((2.5, 4.5) if calm_mode else SOFA_DELAY_RANGE)
        self.cooldown_every = max(1, int(cooldown_every))
        self.cooldown_seconds = float(cooldown_seconds)
        self.ban_wait_seconds = float(ban_wait_seconds)
        self.on_wait = on_wait
        self._req_counter = 0

    @property
    def is_configured(self) -> bool:
        return True

    def _ensure_session(self) -> None:
        if not self._warmed:
            with suppress(Exception):
                if self._session is not None:
                    self._session.get("https://www.sofascore.com/", timeout=8)
                elif self._httpx_client is not None:
                    self._httpx_client.get("https://www.sofascore.com/", timeout=8)
            self._warmed = True

    def _reset_session(self) -> None:
        close_old_connections()
        if cffi_requests is not None:
            profile = random.choice(_IMPERSONATE_PROFILES)
            self._session = cffi_requests.Session(impersonate=profile)
        else:
            with suppress(Exception):
                if self._httpx_client is not None:
                    self._httpx_client.close()
            self._httpx_client = httpx.Client(
                timeout=self.timeout_seconds, headers={**SOFASCORE_HEADERS, "User-Agent": random.choice(_HTTPX_UA_LIST)}, follow_redirects=True,
            )
        self._warmed = False

    def request(self, path: str, params: dict[str, Any] | None = None, for_lineups: bool = False) -> dict[str, Any]:
        global _LAST_SOFA_REQ
        url = f"{self.base_url.rstrip('/')}/{path.lstrip('/')}"
        backoff_waits = (self.ban_wait_seconds,) * 6 if self.calm_mode else (8.0, 20.0)
        resp = None
        for attempt in range(len(backoff_waits) + 1):
            if self.calm_mode and self._req_counter > 0 and self._req_counter % self.cooldown_every == 0:
                if callable(self.on_wait):
                    self.on_wait(f"[COOLDOWN] Auto-rest {int(self.cooldown_seconds)}s after {self._req_counter} requests...")
                time.sleep(self.cooldown_seconds)
                close_old_connections()
            with _SOFA_PACE_LOCK:
                delay = random.uniform(*self.delay_range)
                wait = delay - (time.monotonic() - _LAST_SOFA_REQ)
                if wait > 0:
                    time.sleep(wait)
                _LAST_SOFA_REQ = time.monotonic()
            self._req_counter += 1
            try:
                self._ensure_session()
                if self._session is not None:
                    resp = self._session.get(url, params=params, headers=SOFASCORE_HEADERS, timeout=self.timeout_seconds)
                else:
                    resp = self._httpx_client.get(url, params=params)
            except Exception as exc:
                if attempt < len(backoff_waits):
                    wait_s = backoff_waits[attempt]
                    if callable(self.on_wait):
                        self.on_wait(f"[NETWORK] Temporary disconnect - waiting {int(wait_s)}s and resetting session...")
                    time.sleep(wait_s)
                    self._reset_session()
                    continue
                raise ProviderError("network", "تعذّر الاتصال بـ SofaScore.", str(exc)) from exc

            record_usage(self.provider_name)
            status = int(resp.status_code)
            if status in (403, 429) and attempt < len(backoff_waits):
                wait_s = backoff_waits[attempt] + random.uniform(0.5, 2.5)
                if callable(self.on_wait):
                    self.on_wait(f"[SHIELD] HTTP {status} rate limit - cooling down {int(wait_s)}s & rotating TLS session...")
                time.sleep(wait_s)
                self._reset_session()
                continue
            break

        status = int(resp.status_code)
        if status == 404:
            return {}
        if status == 403:
            raise ProviderError("forbidden", "SofaScore رفض الطلب (403).", sanitize_url(url))
        if status == 429:
            raise ProviderError("rate_limited", "تجاوز حد طلبات SofaScore مؤقتاً (429).", sanitize_url(url))
        if status >= 400:
            raise ProviderError("upstream_error", f"خطأ من SofaScore (HTTP {status}).", sanitize_url(url))
        try:
            data = resp.json()
            return data if isinstance(data, dict) else {"data": data}
        except ValueError as exc:
            raise ProviderError("bad_json", "استجابة غير صالحة من SofaScore.", str(exc)) from exc

    # 1-6: Live & Match Details
    def fetch_event(self, event_id: str | int) -> dict[str, Any]:
        return self.request(f"event/{event_id}")

    def fetch_live_events(self) -> dict[str, Any]:
        return self.request("sport/football/events/live")

    def fetch_scheduled_events(self, date_str: str) -> dict[str, Any]:
        return self.request(f"sport/football/scheduled-events/{date_str}")

    def fetch_lineups(self, event_id: str | int) -> dict[str, Any]:
        return self.request(f"event/{event_id}/lineups")

    def fetch_incidents(self, event_id: str | int) -> dict[str, Any]:
        return self.request(f"event/{event_id}/incidents")

    def fetch_statistics(self, event_id: str | int) -> dict[str, Any]:
        return self.request(f"event/{event_id}/statistics")

    def fetch_graph(self, event_id: str | int) -> dict[str, Any]:
        return self.request(f"event/{event_id}/graph")

    def fetch_player_heatmap(self, event_id: str | int, player_id: str | int) -> dict[str, Any]:
        return self.request(f"event/{event_id}/player/{player_id}/heatmap")

    # 7: Dynamic Categories, Tournaments, Seasons & Standings
    def fetch_categories(self) -> dict[str, Any]:
        return self.request("sport/football/categories")

    def fetch_category_tournaments(self, category_id: str | int) -> dict[str, Any]:
        return self.request(f"category/{category_id}/unique-tournaments")

    def fetch_default_tournaments(self, country_code: str = "EG") -> dict[str, Any]:
        return self.request(f"config/default-unique-tournaments/{country_code}/football")

    def fetch_tournament_seasons(self, tournament_id: str | int) -> dict[str, Any]:
        return self.request(f"unique-tournament/{tournament_id}/seasons")

    def fetch_standings(self, tournament_id: str | int, season_id: str | int) -> dict[str, Any]:
        return self.request(f"unique-tournament/{tournament_id}/season/{season_id}/standings/total")

    def fetch_season_events_next(self, tournament_id: str | int, season_id: str | int, page: int = 0) -> dict[str, Any]:
        return self.request(f"unique-tournament/{tournament_id}/season/{season_id}/events/next/{page}")

    def fetch_season_events_last(self, tournament_id: str | int, season_id: str | int, page: int = 0) -> dict[str, Any]:
        return self.request(f"unique-tournament/{tournament_id}/season/{season_id}/events/last/{page}")

    # 8-10: Teams, Squads (read players[] ONLY!) & Players
    def fetch_team(self, team_id: str | int) -> dict[str, Any]:
        return self.request(f"team/{team_id}")

    def fetch_team_players(self, team_id: str | int) -> dict[str, Any]:
        return self.request(f"team/{team_id}/players")

    def fetch_player(self, player_id: str | int) -> dict[str, Any]:
        return self.request(f"player/{player_id}")

    def fetch_player_season_stats(self, player_id: str | int, tid: str | int, sid: str | int) -> dict[str, Any]:
        return self.request(f"player/{player_id}/unique-tournament/{tid}/season/{sid}/statistics/overall")

    def fetch_player_transfers(self, player_id: str | int) -> dict[str, Any]:
        return self.request(f"player/{player_id}/transfer-history")

    def healthcheck(self) -> tuple[bool, str, list[dict[str, Any]]]:
        data = self.fetch_live_events()
        ok = "events" in data
        count = len(data.get("events") or [])
        return ok, (f"متصل بنجاح ✔ ({count} مباراة مباشرة الآن)" if ok else "استجابة غير متوقعة"), []
