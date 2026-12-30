from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class MasterConfig(AppConfig):
    """Customers, engineering offices, plots and projects (D-012, D-082..D-095)."""

    name = "apps.master"
    verbose_name = _("master data")

    def ready(self) -> None:
        # Imported here: models cannot be imported while the apps are still loading.
        from apps.core import secrets

        from .services import rotate_customer_ids

        # ID numbers use the secrets key, so `rotate_secrets` must rewrite them too.
        secrets.register_rotation(rotate_customer_ids)
