"""Management command: run a single SyncJob by key with optional --dry-run."""

from django.core.management.base import BaseCommand, CommandError

from apps.sync.models import SyncJob
from apps.sync.scheduler import execute_job


class Command(BaseCommand):
    help = "Run a specific SyncJob by its key."

    def add_arguments(self, parser) -> None:
        parser.add_argument("job_key", type=str, help="SyncJob.key to execute")
        parser.add_argument("--dry-run", action="store_true", help="Simulate run without mutating domain models")

    def handle(self, *args, **options) -> None:
        job = SyncJob.objects.filter(key=options["job_key"]).first()
        if not job:
            raise CommandError(f"SyncJob not found: {options['job_key']}")
        run = execute_job(job, dry_run=bool(options.get("dry_run")))
        self.stdout.write(f"[{run.status}] {job.key} (updated={run.updated_count}, failed={run.failed_count})")
