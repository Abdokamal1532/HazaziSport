"""Background scheduler worker: continuously runs due SyncJobs (60s live polling, 10m lineups, etc.)."""

import logging
import time

from django.core.management.base import BaseCommand
from django.db import close_old_connections

from apps.sync.scheduler import run_due_jobs

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Run the background SyncJob scheduler loop continuously (default tick: every 30 seconds)."

    def add_arguments(self, parser) -> None:
        parser.add_argument("--sleep", type=int, default=30, help="Seconds between scheduler ticks (default: 30)")
        parser.add_argument("--once", action="store_true", help="Run due jobs once and exit")

    def handle(self, *args, **options) -> None:
        interval = max(10, int(options["sleep"]))
        once = bool(options["once"])
        self.stdout.write(self.style.SUCCESS(f"▶ Hazazi Sport Background Scheduler started (tick every {interval}s)"))

        while True:
            close_old_connections()
            try:
                runs = run_due_jobs(dry_run=False)
                for r in runs:
                    self.stdout.write(
                        f"  [{r.job.key}] -> {r.status} (+{r.created_count} / ~{r.updated_count})"
                    )
            except Exception as exc:
                logger.exception("Scheduler tick failed: %s", exc)
                self.stderr.write(self.style.ERROR(f"Scheduler error: {exc}"))
            finally:
                close_old_connections()

            if once:
                break
            time.sleep(interval)
