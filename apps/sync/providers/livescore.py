"""LiveScore Public Web API fallback provider (httpx, 0 API key, fast worldwide live scores)."""

from typing import Any

from apps.sync.providers.base import BaseProvider


class LiveScoreProvider(BaseProvider):
    provider_name = "livescore"
    base_url = "https://prod-public-api.livescore.com/v1/api/app"
    timeout_seconds = 8.0
    max_retries = 1

    @property
    def is_configured(self) -> bool:
        return True  # Public web API, no key required

    def build_headers(self) -> dict[str, str]:
        return {
            "Accept": "application/json",
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0.0.0 Safari/537.36",
            "Origin": "https://www.livescore.com",
            "Referer": "https://www.livescore.com/",
        }

    def fetch_live_matches(self) -> dict[str, Any]:
        """Fetch all currently live soccer matches worldwide via LiveScore public feed."""
        return self.request("live/soccer/0.00", params={"MD": "1"})

    @staticmethod
    def parse_live_events(raw: dict[str, Any]) -> list[dict[str, Any]]:
        """Flatten Stages[].Events[] into clean {home, away, home_score, away_score, status, minute}."""
        results: list[dict[str, Any]] = []
        for stage in raw.get("Stages") or []:
            for ev in stage.get("Events") or []:
                t1 = (ev.get("T1") or [{}])[0].get("Nm") or ""
                t2 = (ev.get("T2") or [{}])[0].get("Nm") or ""
                if not t1 or not t2:
                    continue
                eps = str(ev.get("Eps") or "").strip().upper()
                if eps in ("FT", "AET", "AP"):
                    status, minute = "finished", 90
                elif eps == "HT":
                    status, minute = "halftime", 45
                else:
                    status = "live"
                    digits = eps.replace("'", "").split("+")[0]
                    minute = int(digits) if digits.isdigit() else None
                tr1 = str(ev.get("Tr1") or "").strip()
                tr2 = str(ev.get("Tr2") or "").strip()
                results.append({
                    "home": t1,
                    "away": t2,
                    "home_score": int(tr1) if tr1.isdigit() else None,
                    "away_score": int(tr2) if tr2.isdigit() else None,
                    "status": status,
                    "minute": minute,
                })
        return results

    def healthcheck(self) -> tuple[bool, str, list[dict[str, Any]]]:
        data = self.fetch_live_matches()
        ok = "Stages" in data
        count = len(self.parse_live_events(data)) if ok else 0
        return ok, (f"متصل بنجاح ✔ ({count} مباراة مباشرة الآن)" if ok else "استجابة غير متوقعة"), []
