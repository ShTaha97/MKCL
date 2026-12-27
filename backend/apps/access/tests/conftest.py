"""Helpers for the access tests (P1-T03, written first by Opus)."""

import pytest
from rest_framework.test import APIClient

from apps.access.models import Role, RoleAssignment
from apps.accounts.models import User


def grant(user: User, *role_keys: str) -> None:
    """Gives the user seeded roles, by key."""
    for key in role_keys:
        RoleAssignment.objects.create(user=user, role=Role.objects.get(key=key))


def make_role(name: str, *codes: str) -> Role:
    """A custom role holding exactly these permission codes."""
    from apps.access.models import Permission

    role = Role.objects.create(name_en=name, name_ar=name)
    role.permissions.set(Permission.objects.filter(code__in=codes))
    return role


def client_for(user: User) -> APIClient:
    client = APIClient()
    client.force_login(user)
    return client


@pytest.fixture
def superuser() -> User:
    return User.objects.create_superuser("root")
