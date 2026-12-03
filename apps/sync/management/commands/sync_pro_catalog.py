"""Prioritized 3-stage Pro Catalog Sync command (Senior -> Youth -> Women, min-users >= 500)."""

from django.core.management.base import BaseCommand

from apps.sync.tasks.sofascore_pro_catalog import run_pro_catalog_sync


class Command(BaseCommand):
    help = (
        "Prioritized 3-stage SofaScore catalog sync: "
        "1) Senior (Arab -> World -> Europe -> Continents -> Big5 -> Rest), "
        "2) Youth, 3) Women — filtered by --min-users (default 500) with anti-ban & checkpoints."
    )

    def add_arguments(self, parser) -> None:
        parser.add_argument("--min-users", type=int, default=500, help="Minimum SofaScore userCount (default 500).")
        parser.add_argument(
            "--stage",
            choices=["all", "senior", "youth", "women"],
            default="all",
            help="Which stage to run (default: all in order senior -> youth -> women).",
        )
        parser.add_argument("--force", action="store_true", help="Re-sync leagues/teams already checkpointed.")
        parser.add_argument("--enrich-top-players", type=int, default=500, help="Pre-enrich top N stars (0 to skip, default 500).")
        parser.add_argument("--max-leagues", type=int, default=0, help="Limit leagues for testing (0 = ALL).")
        parser.add_argument("--matches-pages", type=int, default=3, help="Max match pages per league (default 3).")
        parser.add_argument("--delay-min", type=float, default=0.8, help="Min random delay in seconds (default 0.8).")
        parser.add_argument("--delay-max", type=float, default=1.5, help="Max random delay in seconds (default 1.5).")
        parser.add_argument("--cooldown-every", type=int, default=150, help="Rest after every N requests (default 150).")
        parser.add_argument("--cooldown-secs", type=float, default=30.0, help="Rest duration in seconds (default 30).")
        parser.add_argument("--ban-wait", type=float, default=300.0, help="Cooldown on HTTP 403/429 (default 300s).")

    def handle(self, *args, **options) -> None:
        self.stdout.write(
            self.style.SUCCESS(
                "[START] Prioritized Pro Catalog Engine (sync_pro_catalog)\n"
                f"        min_users={options['min_users']} | stage={options['stage']} | "
                f"enrich_top_players={options['enrich_top_players']} | "
                f"delay={options['delay_min']}-{options['delay_max']}s | "
                f"cooldown={int(options['cooldown_secs'])}s every {options['cooldown_every']} reqs"
            )
        )
        try:
            res = run_pro_catalog_sync(
                min_users=int(options["min_users"]),
                stage_filter=str(options["stage"]),
                enrich_top_players=int(options["enrich_top_players"]),
                force=bool(options["force"]),
                max_leagues=int(options["max_leagues"]),
                matches_pages=int(options["matches_pages"]),
                delay_range=(float(options["delay_min"]), float(options["delay_max"])),
                cooldown_every=int(options["cooldown_every"]),
                cooldown_seconds=float(options["cooldown_secs"]),
                ban_wait_seconds=float(options["ban_wait"]),
                log=lambda msg: self.stdout.write(msg, ending="\n"),
            )
            self.stdout.write(
                self.style.SUCCESS(
                    f"\n[COMPLETE] Pro Catalog Sync finished! "
                    f"Leagues: {res['leagues_done']} | Teams: {res['teams_synced']} | "
                    f"Players: {res['players_synced']} | Matches: {res['matches_synced']}"
                )
            )
        except KeyboardInterrupt:
            self.stdout.write(
                self.style.WARNING(
                    "\n[PAUSED] Stopped safely (Ctrl+C). All completed leagues & teams are saved in Neon Checkpoint. "
                    "Re-run the same command to resume."
                )
            )
