"""P1-T10: cases the spec file does not cover."""

import re
from typing import Any

import pytest
from django.db import IntegrityError
from rest_framework.exceptions import ValidationError

from apps.access.models import Role
from apps.access.tests.conftest import client_for, grant
from apps.accounts import services
from apps.accounts.models import User
from apps.core.models import AuditEvent

pytestmark = pytest.mark.django_db

URL = "/api/v1/users/"


@pytest.fixture
def admin() -> User:
    user = User.objects.create_user("admin1")
    grant(user, "administrator")
    return user


def test_create_with_roles_the_actor_holds(admin: User) -> None:
    grant(admin, "barcode_manager")
    role = Role.objects.get(key="barcode_manager")
    response = client_for(admin).post(
        URL,
        {"username": "salem", "display_name": "S", "roles": [role.pk]},
        format="json",
    )
    assert response.status_code == 201, response.content
    assert [r["id"] for r in response.json()["user"]["roles"]] == [role.pk]
    assert AuditEvent.objects.filter(action="access.user_roles.changed").exists()


def test_temporary_password_format(admin: User) -> None:
    response = client_for(admin).post(
        URL, {"username": "salem", "display_name": "S"}, format="json"
    )
    password = response.json()["temporary_password"]
    assert re.fullmatch(r"[A-Za-z2-9]{4}(-[A-Za-z2-9]{4}){2}", password)
    assert response.headers["Cache-Control"].count("no-store") == 1


def test_suspend_and_reactivate_twice_record_once(admin: User) -> None:
    nora = User.objects.create_user("nora")
    for _n in range(2):
        services.suspend_user(admin, nora)
    for _n in range(2):
        services.reactivate_user(admin, nora)
    for action in ("accounts.user.suspended", "accounts.user.reactivated"):
        assert AuditEvent.objects.filter(action=action).count() == 1


def test_a_lost_race_for_a_name_is_a_field_error(admin: User) -> None:
    """The check passed for both requests; the database stops the second."""
    User.objects.create_user("salem", "s@example.com")
    with pytest.raises(ValidationError) as caught:
        services.create_user(admin, "salem", {"email": "s@example.com"})
    detail: Any = caught.value.detail
    assert set(detail) == {"username", "email"}


def test_a_lost_race_for_an_email_on_edit(admin: User) -> None:
    User.objects.create_user("salem", "s@example.com")
    other = User.objects.create_user("other")
    with pytest.raises(ValidationError):
        services.update_user(admin, other, {"email": "S@example.com"})


def test_other_integrity_errors_are_not_hidden(
    admin: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(*args: object, **kwargs: object) -> None:
        raise IntegrityError("something else")

    monkeypatch.setattr(User, "save", fail)
    with pytest.raises(IntegrityError):
        services.create_user(admin, "salem", {})
