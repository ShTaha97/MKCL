"""P1-T04: role changes write the audit trail (D-054).

- access.role.created / updated / deleted: target=role; before/after are
  {"name_en", "name_ar", "description", "permissions": [sorted codes]}
  (created: before None; deleted: after None).
- access.user_roles.changed: target=user; before/after {"roles": [sorted role
  name_en]}. Nothing is recorded when the set did not change.
"""

import pytest

from apps.access.models import Role
from apps.accounts.models import User
from apps.core.models import AuditEvent

from .conftest import client_for

pytestmark = pytest.mark.django_db

ROLES_URL = "/api/v1/access/roles/"


def last(action: str) -> AuditEvent:
    event = AuditEvent.objects.filter(action=action).order_by("-id").first()
    assert event is not None, action
    return event


def test_role_create_update_delete(superuser: User) -> None:
    client = client_for(superuser)
    created = client.post(
        ROLES_URL,
        {"name_en": "Night", "name_ar": "ليلي", "permissions": ["lab.access"]},
        format="json",
    ).json()
    event = last("access.role.created")
    assert event.actor_id == superuser.pk
    assert event.target_type == "access.role"
    assert event.target_id == str(created["id"])
    assert event.before is None
    assert event.after == {
        "name_en": "Night",
        "name_ar": "ليلي",
        "description": "",
        "permissions": ["lab.access"],
    }

    client.patch(
        f"{ROLES_URL}{created['id']}/",
        {"permissions": ["lab.access", "lab.samples.manage"]},
        format="json",
    )
    event = last("access.role.updated")
    assert event.before is not None and event.after is not None
    assert event.before["permissions"] == ["lab.access"]
    assert event.after["permissions"] == ["lab.access", "lab.samples.manage"]

    client.delete(f"{ROLES_URL}{created['id']}/")
    event = last("access.role.deleted")
    assert event.before is not None
    assert event.before["name_en"] == "Night"
    assert event.after is None


def test_refused_changes_are_not_recorded(superuser: User) -> None:
    driller = Role.objects.get(key="driller")
    client_for(superuser).delete(f"{ROLES_URL}{driller.pk}/")  # 409, seeded
    assert not AuditEvent.objects.filter(action="access.role.deleted").exists()


def test_user_role_changes(superuser: User) -> None:
    staff = User.objects.create_user("staff")
    url = f"/api/v1/access/users/{staff.pk}/roles/"
    driller = Role.objects.get(key="driller")
    lab = Role.objects.get(key="lab_access")
    client = client_for(superuser)

    client.put(url, {"roles": [driller.pk, lab.pk]}, format="json")
    event = last("access.user_roles.changed")
    assert event.target_type == "accounts.user"
    assert event.target_id == str(staff.pk)
    assert event.before == {"roles": []}
    assert event.after == {"roles": sorted([driller.name_en, lab.name_en])}

    client.put(url, {"roles": [driller.pk, lab.pk]}, format="json")  # no change
    assert AuditEvent.objects.filter(action="access.user_roles.changed").count() == 1
