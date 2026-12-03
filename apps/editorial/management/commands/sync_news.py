"""Management command to sync all new sports news from Yalla Shoot (one-shot or 5-min --watch loop)."""

from __future__ import annotations

import time
from datetime import datetime, timedelta

from django.core.management.base import BaseCommand

from apps.editorial.models import Article
from apps.editorial.news_importer import sync_yallashoot_news
from apps.editorial.news_scraper import extract_ys_id


class Command(BaseCommand):
    help = "Fetch ALL new articles from Yalla Shoot chronological feed, rewrite with Gemini 3.8 Flash & publish."

    def add_arguments(self, parser) -> None:
        parser.add_argument("--max-articles", type=int, default=0, help="Max articles per cycle (0 = ALL newly published).")
        parser.add_argument("--initial-limit", type=int, default=5, help="Initial batch size when DB has 0 imported articles.")
        parser.add_argument("--max-pages", type=int, default=20, help="Max Yalla Shoot feed pages to scan per cycle.")
        parser.add_argument("--watch", action="store_true", help="Run continuously and print live terminal logs every interval.")
        parser.add_argument("--interval", type=int, default=300, help="Seconds between checks in --watch mode (default: 300 = 5 min).")
        parser.add_argument("--cycles", type=int, default=0, help="Stop after N cycles in --watch mode (0 = infinite).")

    def _emit(self, msg: str) -> None:
        self.stdout.write(msg)
        self.stdout.flush()

    def _run_cycle(self, cycle: int, options: dict) -> dict:
        t0 = time.monotonic()
        now_s = datetime.now().strftime("%H:%M:%S")
        saved_urls = list(
            Article.objects.exclude(source_url__isnull=True).exclude(source_url="").values_list("source_url", flat=True)
        )
        max_id = max((extract_ys_id(u) for u in saved_urls), default=0)
        self._emit("=" * 68)
        self._emit(f"[NEWS CHECK | Cycle #{cycle} | {now_s}] Checking Yalla Shoot chronological feed...")
        self._emit(f"  DB saved={len(saved_urls)} | latest_ys_id={max_id} | max_pages={options['max_pages']}")

        res = sync_yallashoot_news(
            max_articles=int(options["max_articles"]),
            initial_limit=int(options["initial_limit"]),
            max_pages=int(options["max_pages"]),
            log=self._emit,
        )
        elapsed = round(time.monotonic() - t0, 2)
        summary = (
            f"  Result: found={res['found']} | published={res['published']} | "
            f"drafts={res['drafts']} | errors={res['errors']} | elapsed={elapsed}s"
        )
        self._emit(self.style.SUCCESS(summary) if res["errors"] == 0 else self.style.WARNING(summary))
        return res

    def handle(self, *args, **options) -> None:
        watch = bool(options["watch"])
        interval = max(10, int(options["interval"]))
        max_cycles = int(options["cycles"])

        if not watch:
            self._run_cycle(1, options)
            self._emit("=" * 68)
            return

        self._emit(
            self.style.NOTICE(
                f"[NEWS WATCH STARTED] Checking every {interval}s ({interval // 60} min). Press Ctrl+C to stop."
            )
        )
        cycle = 0
        try:
            while True:
                cycle += 1
                self._run_cycle(cycle, options)
                if max_cycles > 0 and cycle >= max_cycles:
                    self._emit("=" * 68)
                    break
                next_at = (datetime.now() + timedelta(seconds=interval)).strftime("%H:%M:%S")
                self._emit(f"  Next automatic check at {next_at} (sleeping {interval}s)...")
                self._emit("=" * 68)
                time.sleep(interval)
        except KeyboardInterrupt:
            self._emit("\n[NEWS WATCH STOPPED] Exiting cleanly.")
