"""P1-T03: the catalogue reaches the database (D-003, D-039).

`apps.access.sync.sync_permissions()` (also the `sync_permissions` command, and
run automatically after `migrate`) reads `apps.access.catalogue.CATALOGUE` and
`apps.access.seed.SEEDED_ROLES` at call time.
"""

import pytest
from django.core.management import call_command

from apps.access import catalogue, seed
from apps.access.catalogue import PermissionSpec
from apps.access.models import Permission, Role, RoleAssignment
from apps.access.seed import SEEDED_ROLES
from apps.access.sync import sync_permissions

pytestmark = pytest.mark.django_db


def active_codes() -> set[str]:
    return set(Permission.objects.filter(is_active=True).values_list("code", flat=True))


def test_migrate_already_synced_the_catalogue_and_roles() -> None:
    assert active_codes() == set(catalogue.CODES)
    assert set(Role.objects.filter(is_seeded=True).values_list("key", flat=True)) == {
        r.key for r in SEEDED_ROLES
    }


def test_seeded_roles_hold_their_permissions_and_nobody_holds_them() -> None:
    for spec in SEEDED_ROLES:
        role = Role.objects.get(key=spec.key)
        assert set(role.permissions.values_list("code", flat=True)) == spec.permissions
        assert role.name_en == spec.name_en
        assert role.name_ar == spec.name_ar
        assert role.legacy_key == spec.legacy_key
    assert not RoleAssignment.objects.exists()


def test_permission_rows_carry_module_and_labels() -> None:
    row = Permission.objects.get(code="barcode.report.final_approve")
    assert row.module == "barcode"
    assert row.label_en and row.label_ar


def test_sync_is_idempotent() -> None:
    before = (Permission.objects.count(), Role.objects.count())
    sync_permissions()
    call_command("sync_permissions")
    assert (Permission.objects.count(), Role.objects.count()) == before


def test_sync_never_overwrites_an_admins_edit_of_a_seeded_role() -> None:
    role = Role.objects.get(key="barcode_accountant")
    role.name_en = "Accounts"
    role.permissions.remove(Permission.objects.get(code="barcode.customer.create"))
    role.save()

    sync_permissions()

    role.refresh_from_db()
    assert role.name_en == "Accounts"
    assert not role.permissions.filter(code="barcode.customer.create").exists()


def test_a_code_removed_from_the_catalogue_becomes_inactive(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    kept = tuple(p for p in catalogue.CATALOGUE if p.code != "lab.geo_tools.use")
    monkeypatch.setattr(catalogue, "CATALOGUE", kept)
    sync_permissions()
    row = Permission.objects.get(code="lab.geo_tools.use")
    assert row.is_active is False

    monkeypatch.setattr(
        catalogue,
        "CATALOGUE",
        (*kept, PermissionSpec("lab.geo_tools.use", "New label", "تسمية")),
    )
    sync_permissions()
    row.refresh_from_db()
    assert row.is_active is True
    assert row.label_en == "New label"


def test_a_new_seeded_role_is_created_on_the_next_sync(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    extra = seed.RoleSpec("extra", "Extra", "إضافي", frozenset({"lab.access"}))
    monkeypatch.setattr(seed, "SEEDED_ROLES", (*seed.SEEDED_ROLES, extra))
    sync_permissions()
    role = Role.objects.get(key="extra")
    assert role.is_seeded
    assert list(role.permissions.values_list("code", flat=True)) == ["lab.access"]


def test_a_name_clash_with_an_admins_role_skips_the_new_seeded_role(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """A later release must never make `migrate` fail on an admin's data."""
    Role.objects.create(name_en="Extra", name_ar="إضافي")
    extra = seed.RoleSpec("extra", "Extra", "إضافي", frozenset({"lab.access"}))
    monkeypatch.setattr(seed, "SEEDED_ROLES", (*seed.SEEDED_ROLES, extra))

    sync_permissions()

    assert not Role.objects.filter(key="extra").exists()
    assert "extra" in caplog.text
