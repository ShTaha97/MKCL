from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class SamplesConfig(AppConfig):
    """Lab samples «العينات» (Phase 9)."""

    name = "apps.samples"
    label = "samples"
    verbose_name = _("lab samples")

    def ready(self) -> None:
        from apps.core import trial
        from apps.lab import services as lab

        from . import services
        from .models import Sample

        trial.register(Sample)
        lab.register_task_kinds(*services.TASK_KINDS)
