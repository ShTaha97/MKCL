"""P1-T11: `manage.py e2e_seed` (D-078). Written first, by Opus.

Creates or resets the accounts the end-to-end tests sign in with, in the local
development database only:
- refuses (CommandError) unless settings.DEBUG is on;
- `e2e_admin`: a superuser (both sections, every permission);
- `e2e_barcode`: holds exactly the seeded `barcode_manager` role (one section);
- every run sets fresh random passwords (set_password, so old sessions end), and
  makes both accounts active with must_change_password False;
- prints only JSON to stdout:
  {"admin": {"username", "password"}, "barcode": {"username", "password"}};
- never touches any other account.
"""

import json
from io import StringIO
from typing import Any

import pytest
from django.contrib.auth.password_validation import validate_password
from django.core.management import CommandError, call_command

from apps.access.models import Role, RoleAssignment
from apps.accounts.models import User

pytestmark = pytest.mark.django_db

GOOD = "Granite-Slab-Window-3"


def seed() -> dict[str, dict[str, str]]:
    out = StringIO()
    call_command("e2e_seed", stdout=out)
    data: dict[str, dict[str, str]] = json.loads(out.getvalue())
    return data


def test_refuses_outside_development(settings: Any) -> None:
    settings.DEBUG = False
    with pytest.raises(CommandError):
        call_command("e2e_seed", stdout=StringIO())
    assert not User.objects.filter(username__startswith="e2e_").exists()


def test_creates_the_two_accounts(settings: Any) -> None:
    settings.DEBUG = True
    data = seed()
    assert set(data) == {"admin", "barcode"}

    admin = User.objects.get(username="e2e_admin")
    assert data["admin"]["username"] == "e2e_admin"
    assert admin.is_superuser
    assert admin.check_password(data["admin"]["password"])

    barcode = User.objects.get(username="e2e_barcode")
    assert not barcode.is_superuser
    assert barcode.check_password(data["barcode"]["password"])
    roles = RoleAssignment.objects.filter(user=barcode).values_list("role", flat=True)
    assert list(roles) == [Role.objects.get(key="barcode_manager").pk]

    for user in (admin, barcode):
        assert user.is_active
        assert not user.must_change_password
        validate_password(data["admin" if user.is_superuser else "barcode"]["password"])


def test_a_second_run_resets_them(settings: Any) -> None:
    settings.DEBUG = True
    first = seed()
    barcode = User.objects.get(username="e2e_barcode")
    barcode.is_active = False
    barcode.must_change_password = True
    barcode.save()
    RoleAssignment.objects.filter(user=barcode).delete()
    version = barcode.password_version

    second = seed()
    assert second["barcode"]["password"] != first["barcode"]["password"]
    barcode.refresh_from_db()
    assert barcode.is_active
    assert not barcode.must_change_password
    assert barcode.password_version > version
    assert RoleAssignment.objects.filter(user=barcode).count() == 1
    assert User.objects.filter(username__startswith="e2e_").count() == 2


def test_never_touches_other_accounts(settings: Any) -> None:
    settings.DEBUG = True
    other = User.objects.create_user("nora", "nora@example.com", GOOD)
    before = (other.password, other.password_version, other.is_active)
    seed()
    other.refresh_from_db()
    assert (other.password, other.password_version, other.is_active) == before
