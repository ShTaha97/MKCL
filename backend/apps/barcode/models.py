"""The barcode & reports register (spec §4.1, P3-T01).

Change these records through `apps.barcode.services`, which holds the workflow
rules, writes the history, the audit log and the notifications. Nothing here is
ever hard-deleted: a report goes to status 6 and a version gets `is_deleted`.
"""

import re
import secrets
from typing import Any

from django.conf import settings
from django.db import models
from django.db.models.functions import Lower
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.models import StoredFile
from apps.master.models import EngineeringOffice, Project

# Spec §4.1: English letters and digits, 2-39 characters.
NUMBER_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9/._-]{1,38}$")
_DIGIT_RUNS = re.compile(r"[0-9]+")
TOKEN_HEX_LENGTH = 20


def new_token() -> str:
    """80 random bits as 20 lowercase hex characters (D-013). Never changes."""
    return secrets.token_hex(TOKEN_HEX_LENGTH // 2)


def digit_runs(number: str) -> tuple[str, str]:
    """The first and last digit runs of a number, for number search (spec §4.2).

    A run of zeros only is kept as "0", as the old system compared it.
    """
    runs = _DIGIT_RUNS.findall(number)
    if not runs:
        return "", ""
    last = runs[-1] if runs[-1].strip("0") else "0"
    return runs[0], last


class ReportStatus(models.IntegerChoices):
    """Spec §4.2. The Arabic names are kept verbatim (§14)."""

    NEW = 0, "جديد"
    IN_PROGRESS = 1, "قيد التنفيذ"
    DONE = 2, "منجز"
    UPLOADED = 3, "تم رفع التقرير"
    REJECTED = 4, "تم رفض التقرير"
    FINISHED = 5, "منتهي"
    DELETED = 6, "تم حذفه"
    AWAITING_FINAL = 7, "بانتظار الموافقة النهائية"


class ReportType(models.Model):
    """A kind of report with its number prefix (D-114: a small admin screen)."""

    name = models.CharField(_("name"), max_length=200)
    code = models.CharField(_("number prefix"), max_length=20)
    responsible_users = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        blank=True,
        related_name="+",
        verbose_name=_("responsible users"),
    )
    is_archived = models.BooleanField(_("archived"), default=False)
    legacy_id = models.PositiveIntegerField(
        _("old system id"), null=True, blank=True, unique=True
    )
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)

    class Meta:
        verbose_name = _("report type")
        verbose_name_plural = _("report types")
        ordering = ["name", "pk"]

    def __str__(self) -> str:
        return self.name


class Report(models.Model):
    number = models.CharField(_("number"), max_length=40)
    # Derived from `number` on save, for the number search.
    number_first_digits = models.CharField(max_length=40, editable=False, default="")
    number_last_digits = models.CharField(max_length=40, editable=False, default="")
    type = models.ForeignKey(
        ReportType,
        on_delete=models.PROTECT,
        related_name="reports",
        verbose_name=_("type"),
    )
    status = models.PositiveSmallIntegerField(
        _("status"), choices=ReportStatus.choices, default=ReportStatus.IN_PROGRESS
    )
    project = models.ForeignKey(
        Project,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="barcode_reports",
        verbose_name=_("project"),
    )
    office = models.ForeignKey(
        EngineeringOffice,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="barcode_reports",
        verbose_name=_("engineering office"),
    )
    responsible = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("responsible employee"),
    )
    approver = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("approver"),
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("created by"),
    )
    created_at = models.DateTimeField(_("created at"), default=timezone.now)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)
    # The approval of the current version.
    confirmed = models.BooleanField(_("approved"), default=False)
    confirmed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("approved by"),
    )
    confirmed_at = models.DateTimeField(_("approved at"), null=True, blank=True)
    # The uploaded file being worked on; null before the first upload.
    current_version = models.ForeignKey(
        "ReportVersion",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    # The approved version whose stamped copy the QR opens (spec §4.2 step 6).
    served_version = models.ForeignKey(
        "ReportVersion",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    # Never sent by the API (D-013).
    token = models.CharField(
        max_length=TOKEN_HEX_LENGTH, unique=True, default=new_token, editable=False
    )
    stamp_version = models.PositiveSmallIntegerField(_("stamp version"), default=0)
    restamped = models.BooleanField(_("stamped here"), default=False)
    touched = models.BooleanField(_("worked on here"), default=False)
    old = models.BooleanField(_("imported"), default=False)
    legacy_id = models.PositiveIntegerField(
        _("old system id"), null=True, blank=True, unique=True
    )

    class Meta:
        verbose_name = _("report")
        verbose_name_plural = _("reports")
        ordering = ["-created_at", "-pk"]
        constraints = [
            models.UniqueConstraint(
                Lower("number"),
                condition=~models.Q(status=ReportStatus.DELETED),
                name="barcode_report_number_unique",
            )
        ]
        indexes = [
            models.Index(fields=["-created_at", "-id"], name="barcode_report_newest"),
            models.Index(fields=["status"], name="barcode_report_status"),
            models.Index(fields=["number_last_digits"], name="barcode_report_last_dig"),
            models.Index(
                fields=["number_first_digits"], name="barcode_report_first_dig"
            ),
        ]

    def __str__(self) -> str:
        return self.number

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.number_first_digits, self.number_last_digits = digit_runs(self.number)
        if "update_fields" in kwargs and "number" in kwargs["update_fields"]:
            kwargs["update_fields"] = {
                *kwargs["update_fields"],
                "number_first_digits",
                "number_last_digits",
            }
        super().save(*args, **kwargs)


class ReportVersion(models.Model):
    """One uploaded file of a report, with its stamped copy and approval."""

    report = models.ForeignKey(
        Report, on_delete=models.PROTECT, related_name="versions"
    )
    number = models.PositiveSmallIntegerField(_("version"))
    original = models.ForeignKey(
        StoredFile, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    original_name = models.CharField(_("file name"), max_length=255, blank=True)
    stamped = models.ForeignKey(
        StoredFile, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    # An imported report's old-system stamped copy, kept after a restamp.
    old_stamped = models.ForeignKey(
        StoredFile, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    stamp_size = models.PositiveSmallIntegerField(null=True, blank=True)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    uploaded_at = models.DateTimeField(default=timezone.now)
    confirmed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    confirmed_at = models.DateTimeField(null=True, blank=True)
    is_deleted = models.BooleanField(default=False)
    deleted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = _("report version")
        verbose_name_plural = _("report versions")
        ordering = ["report", "number"]
        constraints = [
            models.UniqueConstraint(
                fields=["report", "number"], name="barcode_version_number_unique"
            )
        ]

    def __str__(self) -> str:
        return f"{self.report_id} v{self.number}"


class EntryKind(models.TextChoices):
    HISTORY = "history", _("History")
    NOTE = "note", _("Note")


class ReportEntry(models.Model):
    """A history line or a note (spec §4.1 `hist`, `notes`). Never changed."""

    report = models.ForeignKey(Report, on_delete=models.PROTECT, related_name="entries")
    kind = models.CharField(max_length=10, choices=EntryKind.choices)
    # A stable code for history lines written here; empty for notes and imports.
    action = models.CharField(max_length=40, blank=True)
    text = models.TextField()
    at = models.DateTimeField(default=timezone.now)
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    # The name as shown, also for imported lines whose author has no account.
    author_label = models.CharField(max_length=150, blank=True)

    class Meta:
        verbose_name = _("report entry")
        verbose_name_plural = _("report entries")
        ordering = ["at", "pk"]
        indexes = [models.Index(fields=["report", "kind", "at"], name="barcode_entry")]

    def __str__(self) -> str:
        return f"{self.kind}: {self.text[:40]}"


class BulkAction(models.TextChoices):
    APPROVE = "approve", _("Final approval")
    RESTAMP = "restamp", _("Restamp")


class BulkState(models.TextChoices):
    PENDING = "pending", _("Pending")
    RUNNING = "running", _("Running")
    DONE = "done", _("Done")


class BulkJob(models.Model):
    """Bulk final approval or restamp (D-010; progress kept simple, D-116)."""

    action = models.CharField(max_length=10, choices=BulkAction.choices)
    state = models.CharField(
        max_length=10, choices=BulkState.choices, default=BulkState.PENDING
    )
    report_ids = models.JSONField(default=list)
    # Report id (as text) -> "ok" or an error code; makes a re-run skip work done.
    results = models.JSONField(default=dict)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    created_at = models.DateTimeField(default=timezone.now)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = _("bulk job")
        verbose_name_plural = _("bulk jobs")
        ordering = ["-created_at", "-pk"]

    def __str__(self) -> str:
        return f"{self.action} #{self.pk} ({self.state})"

    @property
    def done_count(self) -> int:
        return sum(1 for value in self.results.values() if value == "ok")

    @property
    def failed_count(self) -> int:
        return sum(1 for value in self.results.values() if value != "ok")
