from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class CompactionConfig(AppConfig):
    """Compaction «الدمك», field density by nuclear gauge (Phase 10)."""

    name = "apps.compaction"
    label = "compaction"
    verbose_name = _("compaction")

    def ready(self) -> None:
        from apps.core import trial
        from apps.lab import services as lab

        from . import services
        from .models import CompactionContract, CompactionRequest

        trial.register(CompactionRequest)
        trial.register(CompactionContract)
        lab.register_task_kinds(*services.TASK_KINDS)
