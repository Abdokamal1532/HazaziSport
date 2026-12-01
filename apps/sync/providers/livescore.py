"""LiveScore Public Web API provider (httpx, 0 API key, live scores, full clock states & incidents)."""

from typing import Any

from apps.sync.providers.base import BaseProvider


def _parse_eps_status(eps_raw: str) -> tuple[str, int | None, str]:
    """Parse LiveScore Eps into (status, minute, clock_display) covering HT, +stoppage, ET, PEN, AET, AP, FT."""
    eps = (eps_raw or "").strip().upper()
    if not eps or eps == "NS":
        return "scheduled", None, ""
    if eps in ("POSTP", "PST"):
        return "postponed", None, "POSTP"
    if eps in ("CANC", "ABAN"):
        return "cancelled", None, eps
    if eps == "AP":
        return "finished", 120, "AP"
    if eps == "AET":
        return "finished", 120, "AET"
    if eps == "FT":
        return "finished", 90, "FT"
    if eps == "HT":
        return "halftime", 45, "HT"
    if eps in ("HT ET", "ET HT", "ET BREAK"):
        return "halftime", 105, "HT ET"
    if eps in ("PEN", "PENS"):
        return "live", 120, "PEN"
    if eps in ("INT", "SUSP"):
        return "live", None, eps
    digits = eps.replace("'", "").split("+")[0].strip()
    minute = int(digits) if digits.isdigit() else None
    clock = eps if "'" in eps or not digits.isdigit() else f"{eps}'"
    return "live", minute, clock


class LiveScoreProvider(BaseProvider):
    provider_name = "livescore"
    base_url = "https://prod-public-api.livescore.com/v1/api/app"
    timeout_seconds = 8.0
    max_retries = 1

    @property
    def is_configured(self) -> bool:
        return True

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

    def fetch_matches_by_date(self, yyyymmdd: str) -> dict[str, Any]:
        """Fetch all soccer matches for a date (live + finished FT/AET/AP + upcoming)."""
        return self.request(f"date/soccer/{yyyymmdd}/0.00", params={"MD": "1"})

    def fetch_match_incidents(self, eid: str | int) -> dict[str, Any]:
        """Fetch all live match incidents (goals, assists, cards, subs, penalties) from LiveScore."""
        return self.request(f"incidents/soccer/{eid}")

    @staticmethod
    def parse_live_events(raw: dict[str, Any]) -> list[dict[str, Any]]:
        """Flatten Stages[].Events[] into clean dicts with exact clock_display & status."""
        results: list[dict[str, Any]] = []
        for stage in raw.get("Stages") or []:
            for ev in stage.get("Events") or []:
                t1 = (ev.get("T1") or [{}])[0].get("Nm") or ""
                t2 = (ev.get("T2") or [{}])[0].get("Nm") or ""
                if not t1 or not t2:
                    continue
                status, minute, clock_display = _parse_eps_status(str(ev.get("Eps") or ""))
                trp1 = str(ev.get("Trp1") or "").strip()
                trp2 = str(ev.get("Trp2") or "").strip()
                if clock_display in ("AP", "PEN") and trp1.isdigit() and trp2.isdigit():
                    clock_display = f"{clock_display}|{trp1}-{trp2}"
                tr1 = str(ev.get("Tr1") or "").strip()
                tr2 = str(ev.get("Tr2") or "").strip()
                results.append({
                    "eid": str(ev.get("Eid") or ""),
                    "home": t1,
                    "away": t2,
                    "home_score": int(tr1) if tr1.isdigit() else None,
                    "away_score": int(tr2) if tr2.isdigit() else None,
                    "status": status,
                    "minute": minute,
                    "clock_display": clock_display,
                })
        return results

    def healthcheck(self) -> tuple[bool, str, list[dict[str, Any]]]:
        data = self.fetch_live_matches()
        ok = "Stages" in data
        count = len(self.parse_live_events(data)) if ok else 0
        return ok, (f"متصل بنجاح ✔ ({count} مباراة مباشرة الآن)" if ok else "استجابة غير متوقعة"), []
