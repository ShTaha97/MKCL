"""The lab's common machinery (Phase 5): tasks, alerts, the intake inbox and the
lab settings. Change them through `apps.lab.services`."""

from django.conf import settings
from django.contrib.contenttypes.models import ContentType
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.idempotency import IdempotentMixin
from apps.core.models import StoredFile
from apps.core.trial import TrialMixin
from apps.master.models import Customer

SYSTEM_LABEL = "النظام"


class Task(models.Model):
    """A typed task (D-123): for one person, or for everyone holding a permission.

    A task linked to a record (and a stage of it) closes itself when that work is
    done: the module calls `close_tasks_for(record, stage)`.
    """

    kind = models.CharField(_("kind"), max_length=60, db_index=True)
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="lab_tasks",
    )
    # A permission code: the task belongs to everyone holding it.
    audience = models.CharField(_("audience permission"), max_length=100, blank=True)
    from_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    text = models.CharField(_("text"), max_length=500)
    due = models.DateField(_("due"), null=True, blank=True)
    link_type = models.ForeignKey(
        ContentType, null=True, blank=True, on_delete=models.CASCADE, related_name="+"
    )
    link_id = models.CharField(max_length=64, blank=True)
    stage = models.CharField(_("stage"), max_length=60, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    done_at = models.DateTimeField(null=True, blank=True)
    done_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    # True when the linked work finished it, not a person.
    closed_automatically = models.BooleanField(default=False)

    class Meta:
        ordering = ["due", "created_at", "pk"]
        indexes = [
            models.Index(fields=["link_type", "link_id"], name="lab_task_link_idx"),
            models.Index(fields=["done_at"], name="lab_task_open_idx"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(assignee__isnull=False) | ~models.Q(audience=""),
                name="lab_task_has_owner",
            )
        ]

    def __str__(self) -> str:
        return self.text

    @property
    def from_label(self) -> str:
        if self.from_user is None:
            return SYSTEM_LABEL
        return self.from_user.display_name or self.from_user.username


class AlertLevel(models.TextChoices):
    BAD = "bad", _("bad")
    WARN = "warn", _("warning")
    INFO = "info", _("information")


class Alert(models.Model):
    """An alert for a department (spec §5.3). One open alert per dedupe key."""

    department = models.CharField(_("department"), max_length=20)
    level = models.CharField(max_length=4, choices=AlertLevel.choices)
    text = models.CharField(_("text"), max_length=500)
    link = models.CharField(_("link"), max_length=300, blank=True)
    key = models.CharField(_("dedupe key"), max_length=200, blank=True)
    since = models.DateTimeField(default=timezone.now)
    recipients = models.ManyToManyField(
        settings.AUTH_USER_MODEL, blank=True, related_name="lab_alerts"
    )
    link_type = models.ForeignKey(
        ContentType, null=True, blank=True, on_delete=models.CASCADE, related_name="+"
    )
    link_id = models.CharField(max_length=64, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )

    class Meta:
        ordering = ["since", "pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["key"],
                condition=models.Q(resolved_at__isnull=True) & ~models.Q(key=""),
                name="lab_alert_one_open_per_key",
            )
        ]

    def __str__(self) -> str:
        return self.text


class InboxStatus(models.TextChoices):
    NEW = "new", _("new")
    HANDLED = "handled", _("handled")
    DISMISSED = "dismissed", _("dismissed")


class InboxItem(TrialMixin, IdempotentMixin, models.Model):
    """A pasted WhatsApp message (D-011): the honest replacement of the old inbox.

    `suggestion` holds the fields Claude read, or a person typed; a person
    confirms them before anything is created.
    """

    text = models.TextField(_("message"))
    sender_name = models.CharField(_("sender name"), max_length=150, blank=True)
    sender_phone = models.CharField(_("sender phone"), max_length=32, blank=True)
    status = models.CharField(
        max_length=10, choices=InboxStatus.choices, default=InboxStatus.NEW
    )
    suggestion = models.JSONField(default=dict, blank=True)
    suggested_by_ai = models.BooleanField(default=False)
    customer = models.ForeignKey(
        Customer, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(default=timezone.now, db_index=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    handled_at = models.DateTimeField(null=True, blank=True)
    handled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )

    class Meta:
        ordering = ["-created_at", "-pk"]
        verbose_name = _("inbox message")
        verbose_name_plural = _("inbox messages")

    def __str__(self) -> str:
        return self.text[:50]

    @property
    def suggestion_or_none(self) -> dict[str, str] | None:
        """The suggested request with every field, or None before there is one."""
        if not self.suggestion:
            return None
        from apps.ai.service import INTAKE_FIELDS

        return {name: str(self.suggestion.get(name, "")) for name in INTAKE_FIELDS}


class LabSetting(models.Model):
    """One typed setting by key; the keys and types are in `apps.lab.settings`."""

    key = models.CharField(max_length=60, unique=True)
    value = models.JSONField()
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )

    def __str__(self) -> str:
        return self.key


class LabTemplate(models.Model):
    """An uploaded template file (spec §6.6 custom templates, §7 letters)."""

    name = models.CharField(_("name"), max_length=150)
    notes = models.CharField(_("notes"), max_length=500, blank=True)
    file = models.ForeignKey(StoredFile, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(default=timezone.now)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )

    class Meta:
        ordering = ["name", "pk"]

    def __str__(self) -> str:
        return self.name
