"""The audit log (D-052, D-054) and the encrypted secrets store (D-053)."""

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
