"""Shared Google Service Account OAuth helper (with exact diagnostics) & growth math utilities."""

from __future__ import annotations

import json
import os
from typing import Any

from django.conf import settings


def get_google_session(scopes: list[str]) -> tuple[Any | None, str]:
    """Build google.auth AuthorizedSession from GOOGLE_SERVICE_ACCOUNT_JSON or credentials file.

    Returns (session, error_message). Never hides the real reason auth failed.
    """
    from google.auth.transport.requests import AuthorizedSession
    from google.oauth2 import service_account

    errors: list[str] = []

    for env_name in ("GOOGLE_SERVICE_ACCOUNT_JSON", "GOOGLE_APPLICATION_CREDENTIALS"):
        raw = os.environ.get(env_name, "").strip()
        if not raw:
            continue
        if (raw.startswith("'") and raw.endswith("'")) or (raw.startswith('"') and raw.endswith('"')):
            raw = raw[1:-1].strip()

        if raw.startswith("{"):
            try:
                try:
                    info = json.loads(raw, strict=False)
                except Exception:
                    info = json.loads(raw.replace("\r\n", "\\n").replace("\n", "\\n"), strict=False)
                if isinstance(info.get("private_key"), str) and "\\n" in info["private_key"]:
                    info["private_key"] = info["private_key"].replace("\\n", "\n")
                creds = service_account.Credentials.from_service_account_info(info, scopes=scopes)
                return AuthorizedSession(creds), ""
            except Exception as exc:
                errors.append(f"{env_name} JSON parse error: {exc}")
        elif env_name == "GOOGLE_SERVICE_ACCOUNT_JSON":
            errors.append(
                "GOOGLE_SERVICE_ACCOUNT_JSON لا يبدأ بـ '{' (يبدو أنه بريد أو نص وليس JSON الكامل لحساب الخدمة)."
            )

    cred_path = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS", "").strip()
    if cred_path:
        resolved = cred_path if os.path.isabs(cred_path) else os.path.join(str(settings.BASE_DIR), cred_path)
        if os.path.exists(resolved):
            try:
                creds = service_account.Credentials.from_service_account_file(resolved, scopes=scopes)
                return AuthorizedSession(creds), ""
            except Exception as exc:
                errors.append(f"خطأ في قراءة ملف {cred_path}: {exc}")
        else:
            errors.append(f"ملف GOOGLE_APPLICATION_CREDENTIALS غير موجود على المسار: {resolved}")
    else:
        errors.append("متغير GOOGLE_APPLICATION_CREDENTIALS غير مضبوط في .env")

    return None, " | ".join(errors) if errors else "بيانات Google Service Account غير مضبوطة."


def calc_growth(current: float, previous: float) -> dict[str, Any]:
    if previous and previous > 0:
        pct = round(((current - previous) / previous) * 100, 1)
    elif current > 0:
        pct = 100.0
    else:
        pct = 0.0
    direction = "up" if pct > 0 else ("down" if pct < 0 else "flat")
    return {"pct": pct, "abs_pct": abs(pct), "direction": direction}


def format_duration(seconds: float | int) -> str:
    sec = max(0, int(round(seconds or 0)))
    if sec < 60:
        return f"{sec}ث"
    if sec < 3600:
        m, s = divmod(sec, 60)
        return f"{m}د {s}ث"
    h, rem = divmod(sec, 3600)
    return f"{h}س {rem // 60}د"
