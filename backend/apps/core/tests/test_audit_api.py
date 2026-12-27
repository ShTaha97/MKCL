"""P1-T04: reading the audit log.

GET /api/v1/audit/events/ (permission admin.audit.view): newest first, paged
({count, next, previous, results}, 50 a page). Each event: {id, at, actor_id,
actor_label, action, target_type, target_id, before, after, ip, meta}.
Filters: ?action= (exact, or a prefix ending in "." such as "auth."), ?actor=<id>,
?target_type=, ?target_id=. Read-only: no POST, PUT, PATCH or DELETE.
"""

import pytest
from rest_framework.test import APIClient

from apps.access.models import Role, RoleAssignment
from apps.accounts.models import User
from apps.core.audit import record

pytestmark = pytest.mark.django_db

URL = "/api/v1/audit/events/"


def client_for(user: User) -> APIClient:
    client = APIClient()
    client.force_login(user)
    return client


@pytest.fixture
def auditor() -> User:
    user = User.objects.create_user("auditor")
    RoleAssignment.objects.create(user=user, role=Role.objects.get(key="administrator"))
    return user


def test_needs_the_audit_permission() -> None:
    plain = User.objects.create_user("plain")
    response = client_for(plain).get(URL)
    assert response.status_code == 403
    assert response.json()["code"] == "permission_denied"


def test_lists_newest_first_with_all_fields(auditor: User) -> None:
    record("auth.logout", actor=auditor)
    record("secrets.set", actor=auditor, meta={"name": "anthropic_api_key"})
    body = client_for(auditor).get(URL).json()
    actions = [e["action"] for e in body["results"]]
    assert actions[0] == "secrets.set"
    assert "auth.logout" in actions
    assert set(body["results"][0]) == {
        "id",
        "at",
        "actor_id",
        "actor_label",
        "action",
        "target_type",
        "target_id",
        "before",
        "after",
        "ip",
        "meta",
    }


def test_filters(auditor: User) -> None:
    other = User.objects.create_user("other")
    record("auth.logout", actor=auditor)
    record("auth.logout", actor=other)
    record("secrets.set", actor=other, target=auditor)
    client = client_for(auditor)

    def actions(query: str) -> list[str]:
        return [e["action"] for e in client.get(URL + query).json()["results"]]

    assert set(actions("?action=auth.")) == {"auth.logout"}
    assert actions("?action=secrets.set") == ["secrets.set"]
    assert len(actions(f"?actor={other.pk}")) == 2
    assert actions(f"?target_type=accounts.user&target_id={auditor.pk}") == [
        "secrets.set"
    ]


@pytest.mark.parametrize("method", ["post", "put", "patch", "delete"])
def test_is_read_only(auditor: User, method: str) -> None:
    response = getattr(client_for(auditor), method)(URL, {}, format="json")
    assert response.status_code == 405
