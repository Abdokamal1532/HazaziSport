"""Registry mapping (provider, task_name) to SofaScore & LiveScore ingestion callables."""

from collections.abc import Callable
from typing import Any

from apps.sync.tasks import (
    sofascore_bootstrap,
    sofascore_history,
    sofascore_schedule,
)

TASK_REGISTRY: dict[tuple[str, str], Callable[..., dict[str, Any]]] = {
    ("sofascore", "initial_bootstrap"): sofascore_bootstrap.run_sofascore_initial_bootstrap,
    ("sofascore", "history_15y"): sofascore_history.run_sofascore_15y_history,
    ("sofascore", "live_scores_25s"): sofascore_schedule.run_live_scores_25s,
    ("sofascore", "live_details_60s"): sofascore_schedule.run_live_details_60s,
    ("sofascore", "prematch_lineups"): sofascore_schedule.run_prematch_lineups_twice,
    ("sofascore", "scheduled_30m"): sofascore_schedule.run_scheduled_30m,
    ("livescore", "live_60s"): sofascore_schedule.run_livescore_60s,
}
