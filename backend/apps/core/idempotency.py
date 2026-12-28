"""Idempotent submissions (D-022, D-125).

A field screen that works offline resends what it saved on the device until the
server answers. Each submission carries a client-generated UUID, in the
`Idempotency-Key` header or a `client_uuid` field; the same UUID never creates a
second record.

- A model gets `IdempotentMixin` (a unique, nullable `client_uuid`).
- A service creates through `create_once`, which returns the existing record for
  a UUID it has seen, even when two copies of the request race.
- A view reads the UUID with `client_uuid_from`.
"""

import uuid
from collections.abc import Callable
from typing import TypeVar

from django.db import IntegrityError, models, transaction
from django.utils.translation import gettext_lazy as _
from rest_framework.exceptions import ErrorDetail, ValidationError
from rest_framework.request import Request

HEADER = "Idempotency-Key"
FIELD = "client_uuid"

M = TypeVar("M", bound="IdempotentMixin")


class IdempotentMixin(models.Model):
    client_uuid = models.UUIDField(
        _("client submission id"), null=True, blank=True, unique=True, editable=False
    )

    class Meta:
        abstract = True


def client_uuid_from(request: Request) -> uuid.UUID | None:
    """The submission's UUID from the header, else the body; None if neither."""
    raw = request.headers.get(HEADER)
    if raw is None and isinstance(request.data, dict):
        raw = request.data.get(FIELD)
    if raw in (None, ""):
        return None
    try:
        return uuid.UUID(str(raw))
    except ValueError:
        message = _("The submission id must be a UUID.")
        raise ValidationError(
            {FIELD: [ErrorDetail(str(message), code="invalid_client_uuid")]}
        ) from None


def create_once(
    model: type[M], client_uuid: uuid.UUID | None, create: Callable[[], M]
) -> tuple[M, bool]:
    """Runs `create` unless a record with this UUID exists. Returns (record, created).

    `create` must set `client_uuid` on the record it saves. Without a UUID it
    always creates.
    """
    if client_uuid is None:
        return create(), True
    existing = model._default_manager.filter(client_uuid=client_uuid).first()
    if existing is not None:
        return existing, False
    try:
        with transaction.atomic():
            return create(), True
    except IntegrityError:
        # The same submission won a race; its row is there now.
        found = model._default_manager.filter(client_uuid=client_uuid).first()
        if found is None:
            raise
        return found, False
