# apps/sync — Multi-API Sync Center & Provider Matrix

Isolated multi-provider ingestion engine using unified DTOs (`dto.py`), deterministic status/position/event mappings (`mappings/`), Single Source of Truth write priorities (`priorities.py`), `rapidfuzz` entity resolution (`matching/`), and quota/circuit-breaker protection.

## Provider Matrix

| Provider | Role & Data Provided | Rate Limit | `.env` Variable |
|---|---|---|---|
| **TheSportsDB** | Clubs, crests, venues, players & cutout photos | ~100 req/min (Free key `123`) | `THESPORTSDB_API_KEY` |
| **Football-Data.org** | Fixtures & standings for 12 major competitions | 10 req/min (`X-Auth-Token`) | `FOOTBALL_DATA_TOKEN` |
| **ESPN Public** | Arab league fixtures & live scores (Saudi, Egypt...) | Careful 1 req/sec + cache | *(None — public)* |
| **API-Football v3** | Daily world fixtures, featured lineups & events | 100 req/day (20 reserved for lineups) | `API_FOOTBALL_KEY` |
| **Sportmonks v3** | Plan-covered leagues, fixtures, standings, lineups/events fallback | Per-entity (`SPORTMONKS_RATE_LIMIT_PER_HOUR`) | `SPORTMONKS_API_TOKEN` |

## Commands
- `python manage.py seed_demo` — Seeds leagues, teams, players, matches, lineups, events, 5 providers, 10 default jobs, and demo pending mapping.
- `python manage.py run_due_jobs` — Runs all enabled jobs where `next_run_at <= now`.
- `python manage.py sync_run <job_key> [--dry-run]` — Runs a single job safely with optional dry-run.
