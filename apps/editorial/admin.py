from django.contrib import admin

from apps.editorial.models import AdCampaign, AdGlobalSettings, Article, ArticleRevision, MediaAsset

for model in (Article, ArticleRevision, AdCampaign, AdGlobalSettings, MediaAsset):
    admin.site.register(model)
