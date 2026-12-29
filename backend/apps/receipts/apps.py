from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class ReceiptsConfig(AppConfig):
    """Level receipts «استلام المنسوب» (Phase 8)."""

    name = "apps.receipts"
    label = "receipts"
    verbose_name = _("level receipts")

    def ready(self) -> None:
        from apps.core import trial
        from apps.lab import services as lab

        from . import services
        from .models import LevelReceipt

        trial.register(LevelReceipt)
        lab.register_task_kinds(*services.TASK_KINDS)
        lab.register_today_card(services.morning)
