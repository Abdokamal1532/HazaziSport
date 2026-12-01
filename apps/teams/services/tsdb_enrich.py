"""Team & full squad enrichment powered directly by SofaScore."""

from apps.sync.providers.base import ProviderError
from apps.sync.providers.sofascore import SofaScoreProvider
from apps.sync.tasks.sofascore_bootstrap import _sync_team_squad_sofascore, _upsert_team_full
from apps.teams.models import Team


def enrich_team_from_thesportsdb(team: Team, force_tsdb_players: bool = False) -> tuple[bool, str]:
    """Refresh team profile, venue, coach & full squad directly from SofaScore."""
    if not team.sofascore_id or not str(team.sofascore_id).isdigit():
        return (
            False,
            f"النادي «{team.name}» غير مرتبط بمعرّف SofaScore بعد — شغّل الجلب الشامل من مركز المزامنة أولاً.",
        )

    provider = SofaScoreProvider()
    try:
        updated_team, _ = _upsert_team_full(provider, int(team.sofascore_id), {}, team.country or "")
        created, updated = _sync_team_squad_sofascore(provider, updated_team)
    except ProviderError as exc:
        return False, f"تعذّر تحديث «{team.name}» من SofaScore: {exc.ui_message}"

    return True, f"تم تحديث «{updated_team.name}» وتشكيلته من SofaScore: +{created} جديد · ↻ {updated} محدّث ✔"
