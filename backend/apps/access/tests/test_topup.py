"""D-143 #8: `manage.py roles_topup` adds missing seed codes, add-only.

- a built-in (seeded) role missing a code its seed holds gets it back;
- a code an admin added stays; nothing is ever removed;
- a custom role is never touched, even when it shares no key;
- `--dry-run` reports and changes nothing; every real change is audited;
- a second run finds nothing to do.
"""

from io import StringIO

import pytest
from django.core.management import call_command

from apps.access.models import Permission, Role
from apps.access.tests.conftest import make_role
from apps.access.topup import roles_topup
from apps.core.models import AuditEvent

pytestmark = pytest.mark.django_db


def codes(role: Role) -> set[str]:
    return set(role.permissions.values_list("code", flat=True))


def strip(key: str, *taken: str) -> Role:
    """Makes a seeded role look as if it was created before these codes."""
    role = Role.objects.get(key=key)
    role.permissions.remove(*Permission.objects.filter(code__in=taken))
    return role


def test_nothing_to_do_on_a_fresh_database() -> None:
    assert roles_topup() == {}
    out = StringIO()
    call_command("roles_topup", stdout=out)
    assert "up to date" in out.getvalue()
    assert not AuditEvent.objects.filter(action="access.roles.topped_up").exists()


def test_adds_the_missing_codes_and_keeps_extra_ones() -> None:
    registration = strip("soil_registration", "lab.receipts.register")
    executive = strip("lab_executive", "lab.receipts.view")
    registration.permissions.add(Permission.objects.get(code="lab.finance.manage"))
    custom = make_role("Front desk", "lab.access")

    added = roles_topup()

    assert added == {
        "lab_executive": ["lab.receipts.view"],
        "soil_registration": ["lab.receipts.register"],
    }
    assert "lab.receipts.register" in codes(registration)
    assert "lab.finance.manage" in codes(registration)  # never removed
    assert "lab.receipts.view" in codes(executive)
    assert codes(custom) == {"lab.access"}
    updated = AuditEvent.objects.filter(
        action="access.role.updated", meta__reason="roles_topup"
    )
    assert updated.count() == 2
    summary = AuditEvent.objects.get(action="access.roles.topped_up")
    assert summary.meta["added"] == added
    assert roles_topup() == {}


def test_dry_run_changes_nothing() -> None:
    role = strip("soil_review", "lab.receipts.register")
    out = StringIO()
    call_command("roles_topup", "--dry-run", stdout=out)
    assert "Would add to soil_review: lab.receipts.register" in out.getvalue()
    assert "lab.receipts.register" not in codes(role)
    assert not AuditEvent.objects.filter(action="access.roles.topped_up").exists()
    out = StringIO()
    call_command("roles_topup", stdout=out)
    assert "Added to soil_review: lab.receipts.register" in out.getvalue()
    assert "lab.receipts.register" in codes(role)


def test_a_role_that_is_no_longer_built_in_is_left_alone() -> None:
    role = strip("soil_scheduling", "lab.receipts.register")
    role.is_seeded = False
    role.save()
    assert "soil_scheduling" not in roles_topup()
    assert "lab.receipts.register" not in codes(role)


def test_inactive_codes_are_not_added() -> None:
    role = strip("finance", "lab.receipts.view")
    Permission.objects.filter(code="lab.receipts.view").update(is_active=False)
    assert "finance" not in roles_topup()
    assert "lab.receipts.view" not in codes(role)
