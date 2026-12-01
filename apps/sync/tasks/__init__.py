"""Registry mapping (provider, task_name) to real ingestion callables."""

from collections.abc import Callable
from typing import Any

from apps.sync.tasks import (
    api_football_tasks,
    espn_squads,
    espn_tasks,
    football_data_squads,
    football_data_tasks,
    full_sync_task,
    sofascore_bootstrap,
    sofascore_history,
    sofascore_schedule,
    sportmonks_tasks,
    thesportsdb_full,
    thesportsdb_players_enrich,
    thesportsdb_tasks,
)

TASK_REGISTRY: dict[tuple[str, str], Callable[..., dict[str, Any]]] = {
    ("thesportsdb", "full_sync"): thesportsdb_full.run_full_sync,
    ("thesportsdb", "enrich_incomplete_players"): thesportsdb_players_enrich.run_enrich_all_incomplete_players,
    ("thesportsdb", "fetch_teams"): thesportsdb_tasks.run_fetch_teams,
    ("thesportsdb", "fetch_players"): thesportsdb_tasks.run_fetch_players,
    ("football_data", "fetch_fixtures"): football_data_tasks.run_fetch_fixtures,
    ("football_data", "fetch_standings"): football_data_tasks.run_fetch_standings,
    ("football_data", "fetch_teams_players"): football_data_squads.run_fetch_all_teams_and_players,
    ("espn", "fetch_fixtures"): espn_tasks.run_fetch_fixtures,
    ("espn", "fetch_all_teams_players"): espn_squads.run_fetch_all_teams_and_players,
    ("sofascore", "initial_bootstrap"): sofascore_bootstrap.run_sofascore_initial_bootstrap,
    ("sofascore", "history_15y"): sofascore_history.run_sofascore_15y_history,
    ("sofascore", "live_scores_25s"): sofascore_schedule.run_live_scores_25s,
    ("sofascore", "live_details_60s"): sofascore_schedule.run_live_details_60s,
    ("sofascore", "prematch_lineups"): sofascore_schedule.run_prematch_lineups_twice,
    ("sofascore", "scheduled_30m"): sofascore_schedule.run_scheduled_30m,
    ("api_football", "fetch_fixtures"): api_football_tasks.run_fetch_fixtures,
    ("api_football", "fetch_lineups"): api_football_tasks.run_fetch_upcoming_lineups,
    ("api_football", "fetch_events"): api_football_tasks.run_fetch_live_events,
    ("sportmonks", "fetch_fixtures"): sportmonks_tasks.run_fetch_plan_data,
    ("all", "fast_matches"): full_sync_task.run_fast_matches_sync,
    ("all", "smart_lineups"): full_sync_task.run_smart_lineups_sync,
    ("all", "catalog"): full_sync_task.run_catalog_sync,
    ("all", "full_sync"): full_sync_task.run_full_sync,
}
