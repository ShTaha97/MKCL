"""P1-T03: the server-side checks every later API uses (D-003, D-048).

- `apps.access.checks.codes_for(user) -> frozenset[str]`: the active codes the
  user holds through all their roles; every active code for a superuser; nothing
  for an anonymous or inactive user.
- `has_code(user, code) -> bool`: raises ValueError for a code that is not in the
  catalogue, so a typo fails loudly instead of denying silently.
- `requires(*codes)`: a DRF permission class allowing a signed-in user who holds
  all the codes. Otherwise 403 code "permission_denied".
"""

import pytest
from django.contrib.auth.models import AnonymousUser

from apps.access import catalogue
from apps.access.checks import codes_for, has_code
from apps.access.models import Permission
from apps.accounts.models import User

from .conftest import client_for, grant, make_role

pytestmark = pytest.mark.django_db

PROTECTED_URL = "/api/v1/test-only/needs-final-approve/"


@pytest.fixture
def huda() -> User:
    return User.objects.create_user("huda")


def test_a_user_without_roles_holds_nothing(huda: User) -> None:
    assert codes_for(huda) == frozenset()
    assert not has_code(huda, "barcode.access")


def test_permissions_add_up_across_roles(huda: User) -> None:
    grant(huda, "barcode_engineer", "lab_access", "soil_writer")
    codes = codes_for(User.objects.get(pk=huda.pk))
    assert codes == {
        "barcode.access",
        "barcode.report.create",
        "lab.access",
        "lab.soil.view",
        "lab.soil.write",
    }


def test_superusers_hold_every_active_code(superuser: User) -> None:
    assert codes_for(superuser) == catalogue.CODES
    assert has_code(superuser, "barcode.report.view_deleted")


def test_anonymous_and_inactive_users_hold_nothing(huda: User) -> None:
    grant(huda, "barcode_manager")
    huda.is_active = False
    huda.save()
    assert codes_for(User.objects.get(pk=huda.pk)) == frozenset()
    assert codes_for(AnonymousUser()) == frozenset()


def test_inactive_permissions_are_not_granted(huda: User) -> None:
    grant(huda, "lab_access")
    Permission.objects.filter(code="lab.access").update(is_active=False)
    assert codes_for(User.objects.get(pk=huda.pk)) == frozenset()


def test_unknown_code_is_a_programming_error(huda: User) -> None:
    with pytest.raises(ValueError):
        has_code(huda, "barcode.report.final_aprove")


def test_custom_roles_work_like_seeded_ones(huda: User) -> None:
    role = make_role("Night shift", "lab.access", "lab.samples.manage")
    from apps.access.models import RoleAssignment

    RoleAssignment.objects.create(user=huda, role=role)
    assert codes_for(User.objects.get(pk=huda.pk)) == {
        "lab.access",
        "lab.samples.manage",
    }


# --- The DRF permission class ---------------------------------------------------


@pytest.mark.urls("apps.access.tests.urls")
def test_requires_denies_without_the_code(huda: User) -> None:
    grant(huda, "barcode_manager")
    response = client_for(huda).get(PROTECTED_URL)
    assert response.status_code == 403
    assert response.json()["code"] == "permission_denied"


@pytest.mark.urls("apps.access.tests.urls")
def test_requires_allows_with_the_code(huda: User) -> None:
    grant(huda, "barcode_final_approver")
    assert client_for(huda).get(PROTECTED_URL).status_code == 200


@pytest.mark.urls("apps.access.tests.urls")
def test_requires_asks_anonymous_users_to_sign_in() -> None:
    from rest_framework.test import APIClient

    response = APIClient().get(PROTECTED_URL)
    assert response.status_code == 403
    assert response.json()["code"] == "not_authenticated"


def test_requires_refuses_unknown_codes_when_declared() -> None:
    from apps.access.checks import requires

    with pytest.raises(ValueError):
        requires("no.such.code")


# --- "Who am I" carries the permissions (frontend menus, D-003) -----------------


def test_me_lists_the_users_permissions_sorted(huda: User) -> None:
    grant(huda, "barcode_engineer")
    body = client_for(huda).get("/api/v1/auth/me/").json()
    assert body["permissions"] == ["barcode.access", "barcode.report.create"]


def test_me_lists_every_code_for_a_superuser(superuser: User) -> None:
    body = client_for(superuser).get("/api/v1/auth/me/").json()
    assert body["permissions"] == sorted(catalogue.CODES)
