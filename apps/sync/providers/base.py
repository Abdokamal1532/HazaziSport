"""BaseProvider: unified HTTP gateway with quota check, backoff retries, and secret redaction."""

import logging
import re
import time
from typing import Any

import httpx
from django.conf import settings
from django.utils import timezone

from apps.sync.quota import QuotaExceededError, check_quota, get_usage, record_usage

logger = logging.getLogger(__name__)
TOKEN_PARAM_RE = re.compile(r"(api_token|apikey|token|key)=([^&\s]+)", re.IGNORECASE)


class ProviderError(RuntimeError):
    """Classified provider failure with Arabic UI message and retryability flag."""

    def __init__(self, code: str, ui_message: str, detail: str = "") -> None:
        super().__init__(detail or ui_message)
        self.code = code
        self.ui_message = ui_message
        self.detail = detail


def sanitize_url(url: str) -> str:
    """Strip any secret query tokens before writing URLs to logs or SyncRun.error_text."""
    return TOKEN_PARAM_RE.sub(r"\1=***", url)


class BaseProvider:
    provider_name: str = ""
    base_url: str = ""
    timeout_seconds: float = 12.0
    max_retries: int = 3
    rate_limit_wait_seconds: int = 0

    def __init__(self) -> None:
        cfg = settings.SPORTS_PROVIDERS.get(self.provider_name, {})
        self.api_key: str = cfg.get("api_key", "")

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key)

    def build_headers(self) -> dict[str, str]:
        return {"Accept": "application/json", "User-Agent": "HazaziSport/1.0"}

    def request(
        self,
        path: str,
        params: dict[str, Any] | None = None,
        entity: str = "default",
        for_lineups: bool = False,
    ) -> dict[str, Any]:
        """Single gateway for all external HTTP requests."""
        try:
            check_quota(self.provider_name, entity=entity, for_lineups=for_lineups)
        except QuotaExceededError:
            _, _, window = get_usage(self.provider_name, entity)
            if window == "minute":
                wait_s = max(2, 61 - timezone.now().second)
                time.sleep(wait_s)
                check_quota(self.provider_name, entity=entity, for_lineups=for_lineups)
            else:
                raise
        url = f"{self.base_url.rstrip('/')}/{path.lstrip('/')}"
        safe_url = sanitize_url(url)

        attempts = max(1, int(self.max_retries))
        for attempt in range(1, attempts + 1):
            try:
                with httpx.Client(timeout=self.timeout_seconds) as client:
                    resp = client.get(url, headers=self.build_headers(), params=params)
                if resp.status_code != 429:
                    record_usage(self.provider_name, entity=entity)

                if resp.status_code == 401:
                    raise ProviderError("auth_failed", "مفتاح غير صالح أو مفقود", f"401 {safe_url}")
                if resp.status_code == 403:
                    raise ProviderError("plan_restricted", "هذا المسار غير متاح في خطتك", f"403 {safe_url}")
                if resp.status_code == 404:
                    raise ProviderError("not_found", "غير موجود عند المزوّد", f"404 {safe_url}")
                if resp.status_code == 429:
                    if attempt < self.max_retries:
                        retry_after = resp.headers.get("Retry-After")
                        if retry_after and retry_after.isdigit():
                            wait_s = int(retry_after)
                        else:
                            wait_s = self.rate_limit_wait_seconds or min(4 * attempt, 12)
                        time.sleep(wait_s)
                        continue
                    raise ProviderError("rate_limited", "تم بلوغ حد الطلبات", f"429 {safe_url}")
                if resp.status_code >= 500:
                    if attempt < self.max_retries:
                        time.sleep(attempt)
                        continue
                    raise ProviderError("server_error", "المزوّد لا يستجيب", f"{resp.status_code} {safe_url}")

                return resp.json()
            except ProviderError:
                raise
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                if attempt < self.max_retries:
                    time.sleep(attempt)
                    continue
                logger.warning("Provider timeout %s %s: %s", self.provider_name, safe_url, exc)
                raise ProviderError("timeout", "المزوّد لا يستجيب", f"Timeout {safe_url}") from exc
            except ValueError as exc:
                raise ProviderError("parse_error", "فشل تحويل بيانات", f"JSON error {safe_url}") from exc
        raise ProviderError("server_error", "المزوّد لا يستجيب", safe_url)

    def healthcheck(self) -> tuple[bool, str, list[dict[str, Any]]]:
        raise NotImplementedError
