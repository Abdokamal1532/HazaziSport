from apps.sync.providers.api_football import ApiFootballProvider
from apps.sync.providers.base import BaseProvider, ProviderError
from apps.sync.providers.espn import ESPNProvider
from apps.sync.providers.football_data import FootballDataProvider
from apps.sync.providers.livescore import LiveScoreProvider
from apps.sync.providers.sofascore import SofaScoreProvider
from apps.sync.providers.sportmonks import SportmonksProvider
from apps.sync.providers.thesportsdb import TheSportsDBProvider

PROVIDER_REGISTRY: dict[str, type[BaseProvider]] = {
    "thesportsdb": TheSportsDBProvider,
    "football_data": FootballDataProvider,
    "espn": ESPNProvider,
    "sofascore": SofaScoreProvider,
    "livescore": LiveScoreProvider,
    "api_football": ApiFootballProvider,
    "sportmonks": SportmonksProvider,
}

__all__ = ["PROVIDER_REGISTRY", "BaseProvider", "ProviderError"]
