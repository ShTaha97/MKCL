"""The audit log (D-052, D-054), the encrypted secrets store (D-053), number
counters, private files (D-021, D-058) and the cron job queue (D-111)."""

import uuid
from typing import Any

from django.conf import settings
from django.core.serializers.json import DjangoJSONEncoder
from django.db import models
from django.utils import timezone


class AuditEvent(models.Model):
    """One thing that happened. Write with `apps.core.audit.record`.

    Append-only: triggers in the database refuse UPDATE and DELETE.
    """

    at = models.DateTimeField(default=timezone.now, db_index=True)
    # Deliberately not a foreign key: a row never changes, whatever happens to users.
    actor_id = models.PositiveBigIntegerField(null=True, blank=True, db_index=True)
    actor_label = models.CharField(max_length=150, blank=True)
    action = models.CharField(max_length=100, db_index=True)
    target_type = models.CharField(max_length=100, blank=True)
    target_id = models.CharField(max_length=64, blank=True)
    before = models.JSONField(null=True, blank=True, encoder=DjangoJSONEncoder)
    after = models.JSONField(null=True, blank=True, encoder=DjangoJSONEncoder)
    ip = models.GenericIPAddressField(null=True, blank=True)
    meta = models.JSONField(default=dict, blank=True, encoder=DjangoJSONEncoder)

    class Meta:
        indexes = [
            models.Index(fields=["target_type", "target_id"], name="audit_target_idx")
        ]

    def __str__(self) -> str:
        return f"{self.at:%Y-%m-%d %H:%M:%S} {self.action}"


class Secret(models.Model):
    """An encrypted value. Use `apps.core.secrets`; never register it in the admin."""

    name = models.CharField(max_length=100, unique=True)
    ciphertext = models.TextField()
    updated_at = models.DateTimeField(auto_now=True)
    updated_by_label = models.CharField(max_length=150, blank=True)

    def __str__(self) -> str:
        return self.name


class Counter(models.Model):
    """The last number issued per key. Use `apps.core.counters`, not this model."""

    key = models.CharField(max_length=20, unique=True)
    last_value = models.BigIntegerField()

    def __str__(self) -> str:
        return f"{self.key}: {self.last_value}"


class FileKind(models.TextChoices):
    PDF = "pdf", "PDF"
    IMAGE = "image", "Image"
    # Excel workbooks: calculation and custom templates (P5-T05).
    SHEET = "xlsx", "Excel workbook"


class StoredFile(models.Model):
    """One private file in the object store; never changed after it is created.

    Create with `apps.core.files`, download with `apps.core.files.stream_file`
    from a view that checks permissions.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    storage_key = models.CharField(max_length=255, unique=True)
    name = models.CharField(max_length=255)
    size = models.PositiveBigIntegerField()
    sha256 = models.CharField(max_length=64)
    content_type = models.CharField(max_length=100)
    kind = models.CharField(max_length=10, choices=FileKind.choices)
    created_at = models.DateTimeField(default=timezone.now)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )

    def __str__(self) -> str:
        return self.name

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not self._state.adding:
            raise ValueError("A stored file cannot be changed.")
        super().save(*args, **kwargs)


class UploadSession(models.Model):
    """A chunked upload in progress or finished. Use `apps.core.uploads`."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+"
    )
    name = models.CharField(max_length=255)
    size = models.PositiveBigIntegerField()
    sha256 = models.CharField(max_length=64)
    kind = models.CharField(max_length=10, choices=FileKind.choices)
    part_size = models.PositiveIntegerField()
    part_count = models.PositiveIntegerField()
    received = models.PositiveIntegerField(default=0)
    # Recognises the last part when it is sent again after a network glitch.
    last_part_sha256 = models.CharField(max_length=64, blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)
    # Set once the upload is complete.
    file = models.ForeignKey(
        StoredFile, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )

    def __str__(self) -> str:
        return f"{self.name} ({self.received}/{self.part_count})"


class JobStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    RUNNING = "running", "Running"
    DONE = "done", "Done"
    FAILED = "failed", "Failed"


class QueuedJob(models.Model):
    """A task waiting for the cron runner. Use `apps.core.jobs.enqueue`."""

    task = models.CharField(max_length=200)
    # The arguments, encoded as Celery encodes them.
    payload = models.TextField()
    status = models.CharField(
        max_length=10, choices=JobStatus.choices, default=JobStatus.PENDING
    )
    attempts = models.PositiveSmallIntegerField(default=0)
    error = models.TextField(blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["status", "id"], name="job_queue_idx")]

    def __str__(self) -> str:
        return f"{self.task} ({self.status})"


class PeriodicJobRun(models.Model):
    """When the cron runner last ran a `CELERY_BEAT_SCHEDULE` entry."""

    name = models.CharField(max_length=100, unique=True)
    last_run_at = models.DateTimeField()
    last_error = models.TextField(blank=True)

    def __str__(self) -> str:
        return self.name
