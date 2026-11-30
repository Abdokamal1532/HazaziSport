"""Management command: execute all enabled SyncJobs whose next_run_at <= now."""

from django.core.management.base import BaseCommand

from apps.sync.scheduler import run_due_jobs


class Command(BaseCommand):
    help = "Run all due enabled SyncJobs."

    def add_arguments(self, parser) -> None:
        parser.add_argument("--dry-run", action="store_true", help="Simulate without writing fetched records.")

    def handle(self, *args, **options) -> None:
        runs = run_due_jobs(dry_run=bool(options.get("dry_run")))
        self.stdout.write(self.style.SUCCESS(f"Executed {len(runs)} due job(s)."))
