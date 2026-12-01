from django.apps import AppConfig
from django.db.backends.signals import connection_created
from django.utils.translation import gettext_lazy as _


def _configure_sqlite_wal(sender, connection, **kwargs) -> None:
    """Enable SQLite WAL mode + 60s busy_timeout so concurrent reads & background syncs never lock."""
    if connection.vendor == "sqlite":
        with connection.cursor() as cursor:
            cursor.execute("PRAGMA journal_mode=WAL;")
            cursor.execute("PRAGMA synchronous=NORMAL;")
            cursor.execute("PRAGMA busy_timeout=60000;")


class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.core"
    verbose_name = _("Core Foundations")

    def ready(self) -> None:
        connection_created.connect(_configure_sqlite_wal, dispatch_uid="hazazi_sqlite_wal")
