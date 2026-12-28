"""P2-T01: one shared set of master-data permissions (D-090). Written first, by Opus.

- The catalogue gains seven `master.*` codes (module "master"): MASTER_CODES below.
- The barcode-only codes in RENAMED leave the catalogue (sync marks them inactive),
  and `catalogue.RENAMED` maps each one to its new code.
- `sync_permissions()` gives every role holding an old code the new one, once,
  with an `access.role.updated` audit event (actor none, meta {"reason":
  "catalogue_rename"}). Seeded role definitions use only the new codes.
"""

import pytest

from apps.access import catalogue, seed
from apps.access.models import Permission, Role
from apps.access.sync import sync_permissions
from apps.core.models import AuditEvent

pytestmark = pytest.mark.django_db

MASTER_CODES = {
    "master.customer.create",
    "master.customer.edit",
    "master.customer.view_ids",
    "master.project.delete",
    "master.office.manage",
    "master.plot.edit",
    "master.plot.approve",
}

RENAMED = {
    "barcode.customer.create": "master.customer.create",
    "barcode.customer.edit": "master.customer.edit",
    "barcode.customer.view_ids": "master.customer.view_ids",
    "barcode.project.delete": "master.project.delete",
    "barcode.office.manage": "master.office.manage",
}


def test_catalogue_has_the_master_codes() -> None:
    assert MASTER_CODES <= catalogue.CODES
    assert catalogue.RENAMED == RENAMED
    assert not set(RENAMED) & catalogue.CODES
    active = set(
        Permission.objects.filter(is_active=True).values_list("code", flat=True)
    )
    assert active >= MASTER_CODES
    assert not set(RENAMED) & active
    modules = set(
        Permission.objects.filter(code__in=MASTER_CODES).values_list(
            "module", flat=True
        )
    )
    assert modules == {"master"}


def test_seeded_roles_use_only_current_codes() -> None:
    for role in seed.SEEDED_ROLES:
        assert not set(RENAMED) & set(role.permissions), role.key
        assert set(role.permissions) <= catalogue.CODES, role.key


def test_sync_moves_roles_from_old_codes_to_new_ones() -> None:
    old, _ = Permission.objects.get_or_create(
        code="barcode.customer.create",
        defaults={"module": "barcode", "label_en": "x", "label_ar": "x"},
    )
    role = Role.objects.create(name_en="Old desk", name_ar="مكتب قديم")
    role.permissions.add(old)

    sync_permissions()
    codes = set(role.permissions.values_list("code", flat=True))
    assert "master.customer.create" in codes
    event = AuditEvent.objects.get(action="access.role.updated", target_id=str(role.pk))
    assert event.actor_id is None
    assert event.meta == {"reason": "catalogue_rename"}

    sync_permissions()  # idempotent: no second event
    assert (
        AuditEvent.objects.filter(
            action="access.role.updated", target_id=str(role.pk)
        ).count()
        == 1
    )
