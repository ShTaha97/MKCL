"""The importer's ledger: which old record became which new one (D-002).

It makes a re-run update instead of duplicate, lets it skip records that have not
changed since the last run, and tells records changed here (never overwritten)
from records still as imported.
"""

from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class LegacyLink(models.Model):
    # user, type, office, customer, project, report, audit_log
    kind = models.CharField(_("kind"), max_length=20)
    # The old id, or the old username for accounts.
    key = models.CharField(_("old key"), max_length=200)
    object_id = models.CharField(_("new id"), max_length=64, blank=True)
    # SHA-256 of the old source last imported: unchanged sources are skipped.
    source_hash = models.CharField(max_length=64, blank=True)
    # What the importer wrote, for records without a `touched` flag: a record
    # that no longer matches it was changed here and is kept as it is.
    written = models.JSONField(default=dict, blank=True)
    imported_at = models.DateTimeField(_("imported at"), default=timezone.now)

    class Meta:
        verbose_name = _("imported record")
        verbose_name_plural = _("imported records")
        constraints = [
            models.UniqueConstraint(fields=["kind", "key"], name="legacy_link_unique")
        ]

    def __str__(self) -> str:
        return f"{self.kind} {self.key} -> {self.object_id}"
