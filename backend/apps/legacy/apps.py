from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class LegacyConfig(AppConfig):
    """Moving the old PHP system's data folder in (D-002; P4-T02..T04)."""

    name = "apps.legacy"
    verbose_name = _("old system import")
