"""Sending notifications (D-063, D-064).

Services call `notify` inside the transaction of the change; nothing is written
unless that transaction commits.
"""

import json
from collections.abc import Iterable, Mapping
from typing import Any

from django.conf import settings
from django.core.serializers.json import DjangoJSONEncoder
from django.db import models, transaction

from apps.accounts.models import User

from .kinds import KINDS
from .models import Notification


def notify(
    recipients: Iterable[User],
    kind: str,
    *,
    params: Mapping[str, Any] | None = None,
    target: models.Model | None = None,
    actor: User | None = None,
) -> None:
    """Queues one notification per recipient for after the commit.

    Inactive users and `actor` are skipped. A wrong kind or wrong parameter names
    raise ValueError here; a failure after the commit is only logged, because the
    change itself is already saved.
    """
    if kind not in KINDS:
        raise ValueError(f"Unknown notification kind: {kind}")
    values = dict(params or {})
    if values.keys() != KINDS[kind]:
        raise ValueError(f"{kind} takes the parameters {sorted(KINDS[kind])}")
    try:
        json.dumps(values, cls=DjangoJSONEncoder)
    except TypeError as error:
        raise ValueError(f"{kind} parameters must be JSON values") from error
    # Read now: the caller may change or delete these objects before the commit.
    ids = {user.pk for user in recipients}
    if actor is not None:
        ids.discard(actor.pk)
    target_type = target._meta.label_lower if target is not None else ""
    target_id = str(target.pk) if target is not None else ""

    def deliver() -> None:
        active = User.objects.filter(pk__in=ids, is_active=True)
        user_ids = list(active.order_by("pk").values_list("pk", flat=True))
        Notification.objects.bulk_create(
            Notification(
                recipient_id=user_id,
                kind=kind,
                params=values,
                target_type=target_type,
                target_id=target_id,
            )
            for user_id in user_ids
        )
        for user_id in user_ids:
            _trim(user_id)

    transaction.on_commit(deliver, robust=True)


def _trim(user_id: int) -> None:
    """Deletes all but the user's newest MKCL_NOTIFICATIONS_KEEP notifications."""
    mine = Notification.objects.filter(recipient_id=user_id)
    newest = mine.order_by("-created_at", "-id")[: settings.MKCL_NOTIFICATIONS_KEEP]
    mine.exclude(pk__in=newest.values("pk")).delete()
