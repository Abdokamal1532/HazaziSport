"""Management command: full paced real-API sync for all leagues, standings, teams, players & matches."""

from django.core.management.base import BaseCommand

from apps.leagues.models import League, Standing
from apps.matches.models import Match
from apps.players.models import Player
from apps.sync.models import SyncJob
from apps.sync.scheduler import execute_job
from apps.teams.models import Team


class Command(BaseCommand):
    help = "Run a complete paced real-API sync across Football-Data (10 leagues), ESPN (11 leagues), Sportmonks & TheSportsDB."

    def handle(self, *args, **options) -> None:
        ordered_keys = [
            "fd_teams_players",
            "fd_standings",
            "fd_major_matches",
            "espn_arab_matches",
            "af_daily_fixtures",
            "sm_plan_sync",
            "tsdb_teams_venues",
        ]
        for key in ordered_keys:
            job = SyncJob.objects.filter(key=key).first()
            if not job:
                self.stdout.write(self.style.WARNING(f"Skipping missing job: {key}"))
                continue
            self.stdout.write(f"▶ Running {job.key} ({job.name_ar})...")
            run = execute_job(job, dry_run=False)
            if run.status == "success":
                self.stdout.write(
                    self.style.SUCCESS(
                        f"  ✔ {key}: +{run.created_count} new, ~{run.updated_count} updated ({run.duration_seconds}s)"
                    )
                )
            else:
                self.stdout.write(self.style.ERROR(f"  ✖ {key}: {run.status} — {run.error_text}"))

        self.stdout.write(
            self.style.SUCCESS(
                f"\nFINAL DB TOTALS => "
                f"Leagues: {League.objects.count()} | "
                f"Teams: {Team.objects.count()} | "
                f"Players: {Player.objects.count()} | "
                f"Matches: {Match.objects.count()} | "
                f"Standings: {Standing.objects.count()}"
            )
        )
