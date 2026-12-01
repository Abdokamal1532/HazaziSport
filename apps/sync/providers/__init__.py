from apps.sync.providers.base import BaseProvider, ProviderError
from apps.sync.providers.livescore import LiveScoreProvider
from apps.sync.providers.sofascore import SofaScoreProvider

PROVIDER_REGISTRY: dict[str, type[BaseProvider]] = {
    "sofascore": SofaScoreProvider,
    "livescore": LiveScoreProvider,
}

__all__ = ["PROVIDER_REGISTRY", "BaseProvider", "ProviderError"]
