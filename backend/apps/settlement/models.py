"""Calculation sets and their footings (P7-T02, D-128).

A set belongs to whatever a later phase attaches it to (a soil project, through
`owner`); until then it stands alone with its reference number. Change these
records through `apps.settlement.services`, which recomputes the footings and
writes the audit log.
"""

import datetime

from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.models import StoredFile

from .calc import Kind


def today() -> datetime.date:
    return timezone.localdate()


class CalcMode(models.TextChoices):
    # The server computes the footings and fills the company's workbook.
    AUTO = "auto", _("Automatic")
    # Finished workbooks are uploaded instead.
    MANUAL = "manual", _("Manual (upload Excel)")


class CalculationSet(models.Model):
    """One calculation: its case, shared inputs and English header."""

    owner_type = models.ForeignKey(
        ContentType,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
    )
    owner_id = models.PositiveBigIntegerField(null=True, blank=True)
    owner = GenericForeignKey("owner_type", "owner_id")

    reference = models.CharField(_("reference"), max_length=20)
    tag = models.CharField(_("tag"), max_length=40, blank=True)
    kind = models.CharField(
        _("case"), max_length=10, choices=[(k.value, k.value) for k in Kind]
    )
    mode = models.CharField(
        _("mode"), max_length=10, choices=CalcMode.choices, default=CalcMode.AUTO
    )

    # English header (rows 1-3 of the workbook).
    header_project = models.CharField(max_length=120, default="Residential Building")
    header_district = models.CharField(max_length=60, blank=True)
    header_client = models.CharField(max_length=120, blank=True)
    header_date = models.DateField(default=today)

    # Soil inputs, shared by every footing of the set.
    bearing = models.FloatField(_("bearing capacity (kg/cm2)"), null=True, blank=True)
    es = models.FloatField(_("Es (kPa)"), null=True, blank=True)
    depth = models.FloatField(_("founding depth (m)"), null=True, blank=True)
    # Empty: the templates' 5 m.
    thickness = models.FloatField(_("compressible layer (m)"), null=True, blank=True)
    # From the ground surface; empty means no water.
    water_depth = models.FloatField(_("water level (m)"), null=True, blank=True)

    # Rock inputs (Duncan Wyllie 2005); the template's defaults.
    rock_cd = models.FloatField(null=True, blank=True, default=1.12)
    rock_q = models.FloatField(default=0.27)
    rock_v = models.FloatField(default=0.2)
    rock_j = models.FloatField(default=0.1)
    rock_mr = models.FloatField(default=250)
    rock_qun = models.FloatField(default=25)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-pk"]
        indexes = [models.Index(fields=["owner_type", "owner_id"])]

    def __str__(self) -> str:
        return f"{self.reference} {self.tag}".strip()


class Footing(models.Model):
    """One footing size of a set, with its last computed result."""

    calc_set = models.ForeignKey(
        CalculationSet, on_delete=models.CASCADE, related_name="footings"
    )
    width = models.FloatField(_("B (m)"))
    length = models.FloatField(_("L (m)"))
    # mm; empty when the inputs are not complete or the sheet gives an error.
    settlement = models.FloatField(null=True, blank=True)
    error_code = models.CharField(max_length=40, blank=True)
    details = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["calc_set", "width", "length"], name="settlement_footing_size"
            )
        ]

    def __str__(self) -> str:
        return f"{self.width}x{self.length}"


class SetFile(models.Model):
    """A finished workbook uploaded by hand (manual mode, or alongside)."""

    calc_set = models.ForeignKey(
        CalculationSet, on_delete=models.CASCADE, related_name="files"
    )
    file = models.ForeignKey(StoredFile, on_delete=models.PROTECT, related_name="+")
    name = models.CharField(max_length=255)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    uploaded_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["pk"]

    def __str__(self) -> str:
        return self.name
