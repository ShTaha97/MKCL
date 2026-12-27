"""P1-T01 acceptance tests: the User model (written first, by Opus).

Spec: PROJECT_SUMMARY.md §3.1, decisions D-041 (scope), D-042 (old flags become
roles, so no bcr/bcfull/lab columns), D-043 (no account cap).
"""

import pytest
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import IntegrityError, transaction

from apps.accounts.models import User
from apps.accounts.services import set_password

pytestmark = pytest.mark.django_db

GOOD = "Sand-Dune-Tower-7"


# --- Username rules: lowercase ^[a-z][a-z0-9_.-]{2,30}$ -------------------------


def test_create_user_stores_username_and_email_in_lowercase() -> None:
    user = User.objects.create_user("Ali.Hassan", email="Ali@Example.COM")
    assert user.username == "ali.hassan"
    assert user.email == "ali@example.com"


@pytest.mark.parametrize(
    "username",
    ["abc", "a12", "a_b.c-d", "a" + "b" * 30],  # 3 and 31 characters are the limits
)
def test_valid_usernames_pass_model_validation(username: str) -> None:
    User(username=username, display_name="x").full_clean(exclude=["password"])


@pytest.mark.parametrize(
    "username",
    [
        "ab",  # too short
        "a" + "b" * 31,  # 32 characters: too long
        "1abc",  # must start with a letter
        "_abc",
        "ab c",  # no spaces
        "ab@c.com",  # e-mails are not usernames
        "عمر",  # Latin only
    ],
)
def test_invalid_usernames_are_rejected(username: str) -> None:
    with pytest.raises(ValidationError) as excinfo:
        User(username=username, display_name="x").full_clean(exclude=["password"])
    assert "username" in excinfo.value.message_dict


def test_usernames_are_unique_ignoring_case() -> None:
    User.objects.create_user("sami")
    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.create_user("SAMI")


# --- E-mail: optional, unique (ignoring case) when present ----------------------


def test_many_users_may_have_no_email() -> None:
    User.objects.create_user("first")
    User.objects.create_user("second")
    assert User.objects.filter(email="").count() == 2


def test_email_is_unique_ignoring_case() -> None:
    User.objects.create_user("first", email="team@example.com")
    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.create(username="second", email="TEAM@example.com")


# --- Sign-in lookup: username or e-mail (§3.1, §3.4) ----------------------------


def test_get_by_login_accepts_username_in_any_case_and_spacing() -> None:
    user = User.objects.create_user("nora")
    assert User.objects.get_by_login("  NoRa ") == user


def test_get_by_login_accepts_email_in_any_case() -> None:
    user = User.objects.create_user("nora", email="nora@example.com")
    assert User.objects.get_by_login("Nora@Example.com") == user


def test_get_by_login_raises_does_not_exist_for_unknown_or_blank() -> None:
    User.objects.create_user("nora")
    for identifier in ("nobody", "nobody@example.com", "", "   "):
        with pytest.raises(User.DoesNotExist):
            User.objects.get_by_login(identifier)


# --- Fields and defaults --------------------------------------------------------


def test_profile_fields_and_defaults() -> None:
    user = User.objects.create_user(
        "huda",
        display_name="م. هدى",
        mobile="+966500000000",
        barcode_display_name="هدى",
        legacy_id=42,
    )
    user.refresh_from_db()
    assert user.display_name == "م. هدى"
    assert user.mobile == "+966500000000"
    assert user.barcode_display_name == "هدى"
    assert user.legacy_id == 42
    assert user.is_active is True
    assert user.must_change_password is False
    assert user.last_login is None


def test_old_system_id_is_unique_when_present() -> None:
    User.objects.create_user("first", legacy_id=8)
    User.objects.create_user("second")  # no old id is fine, many times
    User.objects.create_user("third")
    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.create_user("fourth", legacy_id=8)


def test_first_and_last_name_are_replaced_by_display_name() -> None:
    field_names = {f.name for f in User._meta.get_fields()}
    assert "display_name" in field_names
    assert "first_name" not in field_names
    assert "last_name" not in field_names


def test_old_access_flags_are_not_columns() -> None:
    """D-042: barcode role, full, lab and final access live in the RBAC (P1-T03)."""
    field_names = {f.name for f in User._meta.get_fields()}
    for old_flag in ("bcr", "bcfull", "lab", "barcode_role", "is_full", "is_final"):
        assert old_flag not in field_names


def test_str_and_full_name_prefer_display_name() -> None:
    named = User.objects.create_user("omar", display_name="عمر")
    unnamed = User.objects.create_user("zaid")
    assert str(named) == "عمر"
    assert named.get_full_name() == "عمر"
    assert str(unnamed) == "zaid"
    assert unnamed.get_full_name() == "zaid"


# --- Password version (§3.1 `pv`): a change ends all other sessions --------------


def test_set_password_service_bumps_version_and_sets_temporary_flag() -> None:
    user = User.objects.create_user("lina", password=GOOD)
    version = user.password_version

    set_password(user, "Granite-Slab-Window-3", temporary=True)
    user.refresh_from_db()
    assert user.password_version == version + 1
    assert user.must_change_password is True
    assert user.check_password("Granite-Slab-Window-3")

    set_password(user, "Basalt-Column-River-9")
    user.refresh_from_db()
    assert user.password_version == version + 2
    assert user.must_change_password is False


def test_set_password_service_enforces_the_password_rules() -> None:
    user = User.objects.create_user("lina", password=GOOD)
    version = user.password_version
    with pytest.raises(ValidationError):
        set_password(user, "12345678")
    user.refresh_from_db()
    assert user.password_version == version
    assert user.check_password(GOOD)


# --- Project wiring -------------------------------------------------------------


def test_system_checks_pass_with_the_new_model_and_its_admin() -> None:
    call_command("check", fail_level="WARNING")
