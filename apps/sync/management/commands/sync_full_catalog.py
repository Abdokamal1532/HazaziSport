"""Calm, resumable, anti-ban management command to populate 100% of Neon DB from SofaScore."""

from django.core.management.base import BaseCommand

from apps.sync.tasks.sofascore_catalog import run_full_catalog_sync


class Command(BaseCommand):
    help = (
        "Run calm, anti-ban, checkpoint-resumable full SofaScore catalog sync "
        "(ALL leagues & knockout cups, full Venues, Teams, Players & Season Matches) directly into Neon DB."
    )

    def add_arguments(self, parser) -> None:
        parser.add_argument("--force", action="store_true", help="Re-sync even leagues/teams already checkpointed.")
        parser.add_argument("--max-leagues", type=int, default=0, help="Limit leagues for testing (0 = ALL).")
        parser.add_argument(
            "--matches-pages",
            type=int,
            default=3,
            help="Max season match pages per league/cup (default 3 to stay fast & light on Neon 1 GB).",
        )
        parser.add_argument("--delay-min", type=float, default=2.5, help="Min random delay between requests (sec).")
        parser.add_argument("--delay-max", type=float, default=4.5, help="Max random delay between requests (sec).")
        parser.add_argument("--cooldown-every", type=int, default=50, help="Rest after every N requests.")
        parser.add_argument("--cooldown-secs", type=float, default=60.0, help="Rest duration in seconds.")
        parser.add_argument("--ban-wait", type=float, default=300.0, help="Cooldown on HTTP 403/429 in seconds (default 5 min).")

    def handle(self, *args, **options) -> None:
        self.stdout.write(
            self.style.SUCCESS(
                "🚀 بدء العامل الهادئ لتعبئة قاعدة بيانات Neon بالكامل (Anti-Ban + Checkpoint/Resume)\n"
                f"   الإيقاع: {options['delay_min']}–{options['delay_max']}s | "
                f"استراحة: {int(options['cooldown_secs'])}s كل {options['cooldown_every']} طلب | "
                f"تبريد 403/429: {int(options['ban_wait'])}s | صفحات المباريات/بطولة: {options['matches_pages']}"
            )
        )
        try:
            res = run_full_catalog_sync(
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
                    f"\n🎉 اكتملت التعبئة الكاملة بنجاح! "
                    f"البطولات: {res['leagues_done']} | الأندية: {res['teams_synced']} | "
                    f"اللاعبون: {res['players_synced']} | المباريات: {res['matches_synced']}"
                )
            )
        except KeyboardInterrupt:
            self.stdout.write(
                self.style.WARNING(
                    "\n⏸️ تم الإيقاف اليدوي بأمان (Ctrl+C) — جميع البطولات والفرق المكتملة محفوظة في Checkpoint! "
                    "شغّل نفس الأمر مجدداً للاستكمال من نفس النقطة."
                )
            )
