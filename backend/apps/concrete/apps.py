from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class ConcreteConfig(AppConfig):
    """Concrete pours «الخرسانة» (Phase 11)."""

    name = "apps.concrete"
    label = "concrete"
    verbose_name = _("concrete")

    def ready(self) -> None:
        from apps.core import trial
        from apps.lab import services as lab

        from . import services
        from .models import Pour

        trial.register(Pour)
        lab.register_task_kinds(*services.TASK_KINDS)
