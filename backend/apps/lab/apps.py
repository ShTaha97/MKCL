from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class LabConfig(AppConfig):
    """The lab's common machinery (Phase 5): tasks, alerts, inbox, settings."""

    name = "apps.lab"
    label = "lab"
    verbose_name = _("internal lab")

    def ready(self) -> None:
        from apps.core import trial

        from .models import InboxItem
        from .services import unlink_trial

        trial.register(InboxItem)
        trial.register_link_cleaner(unlink_trial)
