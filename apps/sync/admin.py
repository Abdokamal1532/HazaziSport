from django.contrib import admin

from apps.sync.models import (
    ApiUsage,
    LeagueProviderMap,
    PendingMapping,
    ProviderConfig,
    ProviderCoverage,
    SeasonProviderMap,
    SyncJob,
    SyncRun,
)

for model in (ApiUsage, ProviderConfig, ProviderCoverage, SyncJob, SyncRun, PendingMapping, LeagueProviderMap, SeasonProviderMap):
    admin.site.register(model)
