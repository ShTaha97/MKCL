"""Photos shown on the public verification page (D-115).

Change them through `apps.verify.services`, which writes the audit log.
"""

from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.models import StoredFile

ALT_MAX_LENGTH = 200


class VerifyPhoto(models.Model):
    """One lab photo of the page's slideshow, in `position` order."""

    file = models.ForeignKey(
        StoredFile, on_delete=models.PROTECT, related_name="+", verbose_name=_("file")
    )
    # Read aloud by screen readers; the page has a default when it is empty.
    alt = models.CharField(_("description"), max_length=ALT_MAX_LENGTH, blank=True)
    position = models.PositiveIntegerField(_("position"), default=0)
    # Only active photos are shown and served publicly.
    is_active = models.BooleanField(_("shown"), default=True)
    created_at = models.DateTimeField(_("created at"), default=timezone.now)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("created by"),
    )

    class Meta:
        verbose_name = _("verification photo")
        verbose_name_plural = _("verification photos")
        ordering = ["position", "pk"]

    def __str__(self) -> str:
        return self.alt or f"photo {self.pk}"
