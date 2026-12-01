from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class SyncConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.sync"
    verbose_name = _("API Sync Center")

    def ready(self) -> None:
        from apps.sync.background_sync import start_background_live_sync

        start_background_live_sync()
