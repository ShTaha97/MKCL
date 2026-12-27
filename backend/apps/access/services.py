"""Every change to roles and to who holds them, with its rules (D-050, D-051).
Each change that happens is written to the audit log in the same transaction.
"""

from collections.abc import Iterable
from typing import TypedDict

from django.db import transaction
from django.http import HttpRequest
from django.utils.translation import gettext_lazy as _
from rest_framework import status
from rest_framework.exceptions import APIException, ErrorDetail, ValidationError
from rest_framework.request import Request

from apps.accounts.models import User
from apps.core import audit

from .checks import codes_for
from .models import Permission, Role, RoleAssignment


class PermissionNotHeld(APIException):
    status_code = status.HTTP_403_FORBIDDEN
    default_code = "permission_not_held"
    default_detail = _("This role has permissions that you do not have.")


class SuperuserProtected(APIException):
    status_code = status.HTTP_403_FORBIDDEN
    default_code = "superuser_protected"
    default_detail = _("Only a superuser can change a superuser's roles.")


class RoleSeeded(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "role_seeded"
    default_detail = _("A default role cannot be deleted.")


class RoleInUse(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "role_in_use"
    default_detail = _("A role that someone holds cannot be deleted.")


class RoleData(TypedDict, total=False):
    name_en: str
    name_ar: str
    description: str
    permissions: list[Permission]


@transaction.atomic
def save_role(
    actor: User,
    role: Role | None,
    data: RoleData,
    *,
    request: HttpRequest | Request | None = None,
) -> Role:
    """Creates a custom role (`role` is None) or edits an existing one."""
    before = None
    if role is None:
        role = Role()
    else:
        role = Role.objects.select_for_update().get(pk=role.pk)
        _require_held(actor, [role])
        before = _snapshot(role)

    permissions = data.get("permissions")
    if (
        permissions is not None
        and not actor.is_superuser
        and not codes_for(actor).issuperset(p.code for p in permissions)
    ):
        message = _("You can only grant permissions that you have.")
        raise _not_held_field("permissions", str(message))

    role.name_en = data.get("name_en", role.name_en)
    role.name_ar = data.get("name_ar", role.name_ar)
    role.description = data.get("description", role.description)
    role.save()
    if permissions is not None:
        role.permissions.set(permissions)

    after = _snapshot(role)
    if after != before:
        audit.record(
            "access.role.created" if before is None else "access.role.updated",
            actor=actor,
            request=request,
            target=role,
            before=before,
            after=after,
        )
    return role


@transaction.atomic
def delete_role(
    actor: User, role: Role, *, request: HttpRequest | Request | None = None
) -> None:
    # The lock also holds back a concurrent assignment of this role.
    role = Role.objects.select_for_update().get(pk=role.pk)
    _require_held(actor, [role])
    if role.is_seeded:
        raise RoleSeeded
    if role.assignments.exists():
        raise RoleInUse
    # Recorded first: deleting clears the id and the permissions.
    audit.record(
        "access.role.deleted",
        actor=actor,
        request=request,
        target=role,
        before=_snapshot(role),
    )
    role.delete()


@transaction.atomic
def set_user_roles(
    actor: User,
    user: User,
    roles: Iterable[Role],
    *,
    request: HttpRequest | Request | None = None,
) -> None:
    """Replaces the roles the user holds."""
    # Locked so that two changes to one user cannot interleave.
    user = User.objects.select_for_update().get(pk=user.pk)
    if user.is_superuser and not actor.is_superuser:
        raise SuperuserProtected

    wanted = {role.pk for role in roles}
    current = set(
        RoleAssignment.objects.filter(user=user).values_list("role_id", flat=True)
    )
    changed = Role.objects.select_for_update().filter(pk__in=wanted ^ current)
    if not _holds_all(actor, list(changed)):
        message = _("You can only assign or remove roles whose permissions you have.")
        raise _not_held_field("roles", str(message))
    if wanted == current:
        return

    before = _role_names(current)
    RoleAssignment.objects.filter(user=user, role_id__in=current - wanted).delete()
    RoleAssignment.objects.bulk_create(
        RoleAssignment(user=user, role_id=role_id, assigned_by=actor)
        for role_id in sorted(wanted - current)
    )
    audit.record(
        "access.user_roles.changed",
        actor=actor,
        request=request,
        target=user,
        before=before,
        after=_role_names(wanted),
    )


def _snapshot(role: Role) -> dict[str, object]:
    """A role as the audit log keeps it."""
    return {
        "name_en": role.name_en,
        "name_ar": role.name_ar,
        "description": role.description,
        "permissions": sorted(role.permissions.values_list("code", flat=True)),
    }


def _role_names(ids: set[int]) -> dict[str, list[str]]:
    names = Role.objects.filter(pk__in=ids).values_list("name_en", flat=True)
    return {"roles": sorted(names)}


def _holds_all(actor: User, roles: list[Role]) -> bool:
    """Whether the actor holds every active code of these roles (D-050)."""
    if actor.is_superuser:
        return True
    needed = Permission.objects.filter(is_active=True, roles__in=roles)
    return codes_for(actor).issuperset(needed.values_list("code", flat=True))


def roles_with_assignability(actor: User) -> list[tuple[Role, bool]]:
    """Every role, by English name, with whether the actor may give it (D-050)."""
    held = codes_for(actor)
    # Sorted here: the database collation ignores punctuation.
    roles = sorted(
        Role.objects.prefetch_related("permissions"), key=lambda role: role.name_en
    )
    return [
        (
            role,
            actor.is_superuser
            or held.issuperset(p.code for p in role.permissions.all() if p.is_active),
        )
        for role in roles
    ]


def _require_held(actor: User, roles: list[Role]) -> None:
    if not _holds_all(actor, roles):
        raise PermissionNotHeld


def _not_held_field(field: str, message: str) -> ValidationError:
    error = ErrorDetail(message, code="permission_not_held")
    return ValidationError({field: [error]})
