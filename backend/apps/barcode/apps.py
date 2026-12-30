from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class BarcodeConfig(AppConfig):
    """Barcode & reports: the register, its workflow and QR stamping (spec §4)."""

    name = "apps.barcode"
    verbose_name = _("barcode & reports")
