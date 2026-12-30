from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class AiConfig(AppConfig):
    """The Claude service (D-011, D-124): key, model, limits and ID scrubbing."""

    name = "apps.ai"
    label = "ai"
    verbose_name = _("AI service")
