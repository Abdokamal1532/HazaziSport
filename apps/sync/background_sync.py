"""Real 60-second background daemon running automatically inside Django server with terminal logs."""

import os
import sys
import threading
import time
from datetime import datetime

from django.db import close_old_connections

_STARTED = False
_LOCK = threading.Lock()
INTERVAL_SECONDS = 60

_SKIP_COMMANDS = {
    "migrate", "makemigrations", "collectstatic", "shell", "check",
    "test", "seed_demo", "createsuperuser", "dbshell", "showmigrations",
}


def _should_start_background_sync() -> bool:
    """Run ONLY inside the actual web server process (runserver child or gunicorn/uwsgi)."""
    if os.environ.get("PYTEST_CURRENT_TEST") or os.environ.get("DISABLE_AUTO_SYNC") == "1":
        return False
    argv = " ".join(sys.argv).lower()
    if any(cmd in argv.split() for cmd in _SKIP_COMMANDS):
        return False
    if "runserver" in argv:
        # Django's autoreloader spawns a child with RUN_MAIN=true; skip the parent watcher
        return os.environ.get("RUN_MAIN") == "true" or "--noreload" in argv
    return any(srv in argv for srv in ("gunicorn", "uvicorn", "daphne", "wsgi", "asgi"))


def _loop() -> None:
    from apps.matches.models import Match
    from apps.sync.services.live_pulse import run_live_matches_pulse

    time.sleep(3)
    while True:
        ts = datetime.now().strftime("%H:%M:%S")
        print(f"[{ts}] 🔄 [AUTO-SYNC 60s] جاري تحديث المباريات المباشرة والأحداث (LiveScore + SofaScore)...", flush=True)
        close_old_connections()
        try:
            stats = run_live_matches_pulse(force=True)
            live_now = Match.objects.filter(
                status__in=[Match.StatusChoices.LIVE, Match.StatusChoices.HALFTIME]
            ).count()
            ts_done = datetime.now().strftime("%H:%M:%S")
            print(
                f"[{ts_done}] ✔ [AUTO-SYNC 60s] تم التحديث: {live_now} مباشر الآن | "
                f"↻ {stats.get('updated_matches', 0)} مباراة محدّثة | "
                f"+{stats.get('events_added', 0)} حدث جديد | "
                f"🏁 {stats.get('closed_stale', 0)} منتهية تلقائياً",
                flush=True,
            )
        except Exception as exc:
            ts_err = datetime.now().strftime("%H:%M:%S")
            print(f"[{ts_err}] ⚠ [AUTO-SYNC 60s] خطأ مؤقت: {type(exc).__name__}: {exc}", flush=True)
        finally:
            close_old_connections()
        time.sleep(INTERVAL_SECONDS)


def start_background_live_sync() -> None:
    """Ensure exactly one 60-second background live-sync daemon thread is running."""
    global _STARTED
    if not _should_start_background_sync():
        return
    with _LOCK:
        if _STARTED:
            return
        _STARTED = True
        thread = threading.Thread(target=_loop, name="hazazi-auto-sync-60s", daemon=True)
        thread.start()
        print("🚀 [AUTO-SYNC 60s] تم تشغيل التحديث التلقائي في الخلفية كل 60 ثانية ✔", flush=True)
