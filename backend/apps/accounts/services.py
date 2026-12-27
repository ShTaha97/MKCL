from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from django.http import HttpRequest
from rest_framework.request import Request

from apps.core import audit

from .models import User


@transaction.atomic
def set_password(
    user: User,
    raw: str,
    *,
    temporary: bool = False,
    actor: User | None = None,
    request: HttpRequest | Request | None = None,
) -> None:
    """Changes a saved user's password.

    Every deliberate change goes through here: it applies the password rules (D-040)
    and bumps `password_version`, which ends the user's other sessions. The model's
    own `set_password` does not, because Django also calls it to upgrade a hash.
    `actor` is who made the change; the user themselves when not given.
    """
    validate_password(raw, user)
    user.set_password(raw)
    user.password_version += 1
    user.must_change_password = temporary
    user.save(update_fields=["password", "password_version", "must_change_password"])
    audit.record(
        "auth.password.temporary_set" if temporary else "auth.password.changed",
        actor=actor or user,
        target=user,
        request=request,
    )
