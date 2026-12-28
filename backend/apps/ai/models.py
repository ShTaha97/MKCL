"""The AI settings (D-011, D-124). The API key itself lives in the encrypted
secrets store (`apps.core.secrets`, name `anthropic_api_key`), never here."""

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

DEFAULT_MODEL = "claude-sonnet-5-5"


class AiSettings(models.Model):
    """One row (pk 1). Read and write it through `apps.ai.service`."""

    model = models.CharField(_("model"), max_length=100, default=DEFAULT_MODEL)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )

    class Meta:
        verbose_name = _("AI settings")
        verbose_name_plural = _("AI settings")

    def __str__(self) -> str:
        return self.model
