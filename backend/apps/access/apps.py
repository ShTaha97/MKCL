from typing import Any

from django.apps import AppConfig
from django.db import DEFAULT_DB_ALIAS, connections
from django.db.models.signals import post_migrate
from django.utils.translation import gettext_lazy as _


class AccessConfig(AppConfig):
    """Roles and permissions (D-003)."""

    name = "apps.access"
    verbose_name = _("roles and permissions")

    def ready(self) -> None:
        post_migrate.connect(_sync_after_migrate, sender=self)


def _sync_after_migrate(*, using: str, **kwargs: Any) -> None:
    # Imported here: models cannot be imported while the apps are still loading.
    from .models import Permission
    from .sync import sync_permissions

    if using != DEFAULT_DB_ALIAS:
        return
    # `migrate access zero` also sends the signal, with the tables gone.
    if Permission._meta.db_table in connections[using].introspection.table_names():
        sync_permissions()
