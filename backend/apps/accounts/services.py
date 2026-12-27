import secrets
import string
from collections.abc import Iterable
from typing import TypedDict

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.http import HttpRequest
from django.utils.translation import gettext_lazy as _
from rest_framework import status
from rest_framework.exceptions import APIException, ErrorDetail, ValidationError
from rest_framework.request import Request

from apps.access.checks import may_manage
from apps.access.models import Role
from apps.access.services import PermissionNotHeld, SuperuserProtected, set_user_roles
from apps.core import audit

from .models import User, normalize_identifier

# No 0/O, 1/I/l: a temporary password is read out or retyped (D-072).
_UPPER = "ABCDEFGHJKLMNPQRSTUVWXYZ"
_LOWER = "abcdefghijkmnpqrstuvwxyz"
_DIGITS = "23456789"
_DETAILS = ("display_name", "email", "mobile", "barcode_display_name")


class NotForSelf(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "not_for_self"
    default_detail = _("You cannot do this to your own account.")


class UserDetails(TypedDict, total=False):
    display_name: str
    email: str
    mobile: str
    barcode_display_name: str


def username_taken(username: str) -> bool:
    return User.objects.filter(username=normalize_identifier(username)).exists()


def email_taken(email: str, *, exclude: int | None = None) -> bool:
    value = normalize_identifier(email)
    if not value:
        return False
    users = User.objects.filter(email__iexact=value)
    if exclude is not None:
        users = users.exclude(pk=exclude)
    return users.exists()


@transaction.atomic
def create_user(
    actor: User,
    username: str,
    details: UserDetails,
    roles: Iterable[Role] = (),
    *,
    request: HttpRequest | Request | None = None,
) -> tuple[User, str]:
    """A new account with a temporary password, which is returned once (D-072)."""
    user = User(username=username, **details)
    user.set_unusable_password()
    try:
        with transaction.atomic():
            user.save()
    except IntegrityError:
        # Another request took the name or address after it was checked.
        _require_unique(username=user.username, email=user.email)
        raise
    audit.record(
        "accounts.user.created",
        actor=actor,
        request=request,
        target=user,
        after={name: getattr(user, name) for name in ("username", *_DETAILS)},
    )
    password = _temporary_password(user)
    set_password(user, password, temporary=True, actor=actor, request=request)
    if roles := list(roles):
        # A refusal (D-050) rolls the whole account back.
        set_user_roles(actor, user, roles, request=request)
    return user, password


@transaction.atomic
def update_user(
    actor: User,
    user: User,
    details: UserDetails,
    *,
    request: HttpRequest | Request | None = None,
) -> User:
    """Edits the details. The username is fixed (D-074)."""
    user = _locked(actor, user)
    before = {name: getattr(user, name) for name in _DETAILS}
    for name, value in details.items():
        setattr(user, name, value)
    user.email = normalize_identifier(user.email)
    changed = [name for name in _DETAILS if getattr(user, name) != before[name]]
    if not changed:
        return user
    try:
        with transaction.atomic():
            user.save(update_fields=changed)
    except IntegrityError:
        _require_unique(email=user.email, exclude=user.pk)
        raise
    audit.record(
        "accounts.user.updated",
        actor=actor,
        request=request,
        target=user,
        before={name: before[name] for name in changed},
        after={name: getattr(user, name) for name in changed},
    )
    return user


@transaction.atomic
def suspend_user(
    actor: User, user: User, *, request: HttpRequest | Request | None = None
) -> User:
    """Stops sign-in and ends every session (D-073)."""
    _refuse_self(actor, user)
    user = _locked(actor, user)
    if not user.is_active:
        return user
    user.is_active = False
    # So that reactivating cannot revive a session that was idle meanwhile.
    user.password_version += 1
    user.save(update_fields=["is_active", "password_version"])
    audit.record("accounts.user.suspended", actor=actor, request=request, target=user)
    return user


@transaction.atomic
def reactivate_user(
    actor: User, user: User, *, request: HttpRequest | Request | None = None
) -> User:
    user = _locked(actor, user)
    if user.is_active:
        return user
    user.is_active = True
    user.save(update_fields=["is_active"])
    audit.record("accounts.user.reactivated", actor=actor, request=request, target=user)
    return user


@transaction.atomic
def issue_temporary_password(
    actor: User, user: User, *, request: HttpRequest | Request | None = None
) -> str:
    """Replaces the password with a generated one, returned once (D-072)."""
    _refuse_self(actor, user)
    user = _locked(actor, user)
    password = _temporary_password(user)
    set_password(user, password, temporary=True, actor=actor, request=request)
    return password


def _refuse_self(actor: User, user: User) -> None:
    if actor.pk == user.pk:
        raise NotForSelf


def _locked(actor: User, user: User) -> User:
    """The current row, locked, if the actor may change it."""
    user = User.objects.select_for_update().get(pk=user.pk)
    if user.is_superuser and not actor.is_superuser:
        raise SuperuserProtected
    if not may_manage(actor, user):
        # D-075: otherwise a temporary password would let the actor become them.
        raise PermissionNotHeld(_("This person has permissions that you do not have."))
    return user


def _require_unique(
    *, email: str, username: str | None = None, exclude: int | None = None
) -> None:
    errors = {}
    if username is not None and username_taken(username):
        errors["username"] = [_unique_error()]
    if email_taken(email, exclude=exclude):
        errors["email"] = [_unique_error()]
    if errors:
        raise ValidationError(errors)


def _unique_error() -> ErrorDetail:
    return ErrorDetail(str(_("This value is already in use.")), code="unique")


def _temporary_password(user: User) -> str:
    """Three groups of four, such as "Kq7m-Tx4p-Rw9z", that pass the rules."""
    alphabet = _UPPER + _LOWER + _DIGITS
    while True:
        groups = ("".join(secrets.choice(alphabet) for _i in range(4)) for _g in "123")
        password = "-".join(groups)
        if not all(
            any(c in password for c in kind)
            for kind in (string.ascii_uppercase, string.ascii_lowercase, _DIGITS)
        ):
            continue
        try:
            validate_password(password, user)
        except DjangoValidationError:
            continue
        return password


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
