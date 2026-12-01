"""SofaScore Public Football provider using curl_cffi (Chrome TLS impersonation) to bypass 403."""

from typing import Any

import httpx

from apps.sync.providers.base import BaseProvider, ProviderError, sanitize_url
from apps.sync.quota import record_usage

try:
    from curl_cffi import requests as cffi_requests
except ImportError:  # pragma: no cover - optional fallback if curl_cffi not installed
    cffi_requests = None

SOFASCORE_HEADERS = {
    "Origin": "https://www.sofascore.com",
    "Referer": "https://www.sofascore.com/",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
}


class SofaScoreProvider(BaseProvider):
    provider_name = "sofascore"
    base_url = "https://api.sofascore.com/api/v1"
    timeout_seconds = 10.0
    max_retries = 1

    @property
    def is_configured(self) -> bool:
        return True  # Free public API, no key required

    def request(
        self,
        path: str,
        params: dict[str, Any] | None = None,
        for_lineups: bool = False,
    ) -> dict[str, Any]:
        url = f"{self.base_url.rstrip('/')}/{path.lstrip('/')}"
        try:
            if cffi_requests is not None:
                resp = cffi_requests.get(
                    url,
                    params=params,
                    headers=SOFASCORE_HEADERS,
                    impersonate="chrome",
                    timeout=self.timeout_seconds,
                )
            else:
                with httpx.Client(timeout=self.timeout_seconds) as client:
                    resp = client.get(url, params=params, headers=SOFASCORE_HEADERS)
        except Exception as exc:
            raise ProviderError("network", "تعذّر الاتصال بـ SofaScore.", str(exc)) from exc

        record_usage(self.provider_name)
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

    def fetch_live_events(self) -> dict[str, Any]:
        """All live football matches worldwide with scores & minutes."""
        return self.request("sport/football/events/live")

    def fetch_scheduled_events(self, date_str: str) -> dict[str, Any]:
        """All scheduled/finished football matches on YYYY-MM-DD."""
        return self.request(f"sport/football/scheduled-events/{date_str}")

    def fetch_lineups(self, event_id: str | int) -> dict[str, Any]:
        """Official formation, coach, starters & substitutes for an event."""
        return self.request(f"event/{event_id}/lineups")

    def fetch_incidents(self, event_id: str | int) -> dict[str, Any]:
        """Goals, assists, cards & substitutions for an event."""
        return self.request(f"event/{event_id}/incidents")

    def fetch_statistics(self, event_id: str | int) -> dict[str, Any]:
        """Match boxscore statistics (possession, shots, corners, fouls, offsides)."""
        return self.request(f"event/{event_id}/statistics")

    def healthcheck(self) -> tuple[bool, str, list[dict[str, Any]]]:
        data = self.fetch_live_events()
        ok = "events" in data
        count = len(data.get("events") or [])
        return ok, (f"متصل بنجاح ✔ ({count} مباراة مباشرة الآن)" if ok else "استجابة غير متوقعة"), []
