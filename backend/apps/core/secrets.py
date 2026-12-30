"""The encrypted secrets store (D-053).

Values are Fernet-encrypted with `settings.MKCL_SECRETS_KEY`: the first key
encrypts and every listed key decrypts, so a key can be replaced without loss.

Other apps that keep encrypted columns use `encrypt` and `decrypt`, and must
register a rotation: an old key is retired on the strength of `rotate_secrets`.
"""

from collections.abc import Callable

from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.db import transaction
from django.http import HttpRequest
from django.views.decorators.debug import sensitive_variables
from rest_framework.request import Request

from apps.accounts.models import User

from . import audit
from .models import Secret

SECRET_NAMES: frozenset[str] = frozenset({"anthropic_api_key"})


class SecretUnreadable(Exception):
    """No configured key opens the stored value."""


_ROTATIONS: list[Callable[[], int]] = []


def register_rotation(rotation: Callable[[], int]) -> None:
    """`rotation` re-encrypts an app's columns and returns how many rows it wrote.

    `rotate_secrets` calls it inside its transaction.
    """
    if rotation not in _ROTATIONS:
        _ROTATIONS.append(rotation)


@sensitive_variables("text")
def encrypt(text: str) -> str:
    return _cipher().encrypt(text.encode()).decode()


def decrypt(token: str, *, label: str) -> str:
    """`label` names the value in the error; it must not be secret."""
    try:
        return _cipher().decrypt(token.encode()).decode()
    except InvalidToken as error:
        raise SecretUnreadable(label) from error


def reencrypt(token: str, *, label: str) -> str:
    """The same value under the first key."""
    try:
        return _cipher().rotate(token.encode()).decode()
    except InvalidToken as error:
        raise SecretUnreadable(label) from error


@sensitive_variables("value")
@transaction.atomic
def set_secret(
    name: str,
    value: str,
    *,
    actor: User,
    request: HttpRequest | Request | None = None,
) -> None:
    _check_name(name)
    token = encrypt(value)
    Secret.objects.update_or_create(
        name=name,
        defaults={"ciphertext": token, "updated_by_label": actor.username},
    )
    audit.record("secrets.set", actor=actor, request=request, meta={"name": name})


@transaction.atomic
def delete_secret(
    name: str, *, actor: User, request: HttpRequest | Request | None = None
) -> None:
    _check_name(name)
    deleted, _ = Secret.objects.filter(name=name).delete()
    if deleted:
        audit.record(
            "secrets.deleted", actor=actor, request=request, meta={"name": name}
        )


def get_secret(name: str) -> str | None:
    _check_name(name)
    row = Secret.objects.filter(name=name).first()
    if row is None:
        return None
    return decrypt(row.ciphertext, label=name)


def has_secret(name: str) -> bool:
    _check_name(name)
    return Secret.objects.filter(name=name).exists()


@transaction.atomic
def rotate_secrets() -> int:
    """Re-encrypts every secret and registered column with the first key.

    All or nothing.
    """
    rows = list(Secret.objects.select_for_update())
    for row in rows:
        row.ciphertext = reencrypt(row.ciphertext, label=row.name)
        # `updated_at` and `updated_by_label` stay: the value did not change.
        row.save(update_fields=["ciphertext"])
    return len(rows) + sum(rotation() for rotation in _ROTATIONS)


def _cipher() -> MultiFernet:
    keys: list[str] = settings.MKCL_SECRETS_KEY
    if not keys:
        raise ImproperlyConfigured("MKCL_SECRETS_KEY is not set.")
    try:
        return MultiFernet([Fernet(key) for key in keys])
    except ValueError as error:
        raise ImproperlyConfigured(
            "MKCL_SECRETS_KEY holds a value that is not a Fernet key."
        ) from error


def _check_name(name: str) -> None:
    if name not in SECRET_NAMES:
        raise ValueError(f"Unknown secret name: {name}")
