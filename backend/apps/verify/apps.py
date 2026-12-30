from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class VerifyConfig(AppConfig):
    """The public verification page and its photos (D-013, D-115; P4-T01)."""

    name = "apps.verify"
    verbose_name = _("public verification")
