from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class NotificationsConfig(AppConfig):
    """In-app notifications (spec §4.4; D-063..D-065)."""

    name = "apps.notifications"
    verbose_name = _("notifications")
