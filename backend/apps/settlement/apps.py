from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class SettlementConfig(AppConfig):
    """Settlement calculations and the company's workbooks (P7-T02, D-128)."""

    name = "apps.settlement"
    verbose_name = _("settlement calculations")
