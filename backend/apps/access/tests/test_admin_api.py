"""P1-T03: the roles admin API (D-046, D-050, D-051).

Under /api/v1/access/ (lists are plain JSON arrays, no paging):
- GET  permissions/              admin.roles.manage. Active codes:
                                 [{code, module, label_en, label_ar}], sorted by code.
- GET  roles/                    admin.roles.manage. [{id, key, name_en, name_ar,
                                 description, is_seeded, legacy_key, permissions:
                                 [codes, sorted], user_count}], sorted by name_en.
- POST roles/                    admin.roles.manage. {name_en, name_ar,
                                 description?, permissions: [codes]} -> 201.
- GET/PATCH/DELETE roles/<id>/   admin.roles.manage.
- GET/PUT users/<id>/roles/      admin.users.manage. {"roles": [role ids]}.

D-050 (only for non-superusers; superusers may do anything):
- a role may only be given codes the actor holds
  -> 400 fields.permissions code "permission_not_held";
- a role holding codes the actor lacks cannot be edited or deleted
  -> 403 code "permission_not_held";
- roles assigned or removed must hold only codes the actor holds
  -> 400 fields.roles code "permission_not_held";
- a superuser's roles cannot be changed -> 403 code "superuser_protected".
D-051: a seeded role -> 409 "role_seeded"; a role somebody holds -> 409 "role_in_use".
"""

from typing import Any

import pytest

from apps.access import catalogue
from apps.access.models import Permission, Role, RoleAssignment
from apps.accounts.models import User

from .conftest import client_for, grant, make_role

pytestmark = pytest.mark.django_db

PERMISSIONS_URL = "/api/v1/access/permissions/"
ROLES_URL = "/api/v1/access/roles/"


def role_url(role: Role) -> str:
    return f"{ROLES_URL}{role.pk}/"


def user_roles_url(user: User) -> str:
    return f"/api/v1/access/users/{user.pk}/roles/"


def field_codes(response: Any, field: str) -> list[str]:
    assert response.status_code == 400, response.content
    return [error["code"] for error in response.json()["fields"][field]]


@pytest.fixture
def delegate() -> User:
    """A non-superuser administrator who also runs the barcode section."""
    user = User.objects.create_user("delegate")
    grant(user, "administrator", "barcode_manager")
    return user


@pytest.fixture
def staff() -> User:
    return User.objects.create_user("staff")


# --- Access to the API ----------------------------------------------------------


@pytest.mark.parametrize(
    "url", [PERMISSIONS_URL, ROLES_URL, "/api/v1/access/users/1/roles/"]
)
def test_ordinary_users_are_refused(staff: User, url: str) -> None:
    grant(staff, "barcode_manager")
    response = client_for(staff).get(url)
    assert response.status_code == 403
    assert response.json()["code"] == "permission_denied"


# --- Reading --------------------------------------------------------------------


def test_permissions_list_is_the_active_catalogue(superuser: User) -> None:
    Permission.objects.filter(code="lab.geo_tools.use").update(is_active=False)
    body = client_for(superuser).get(PERMISSIONS_URL).json()
    assert [p["code"] for p in body] == sorted(catalogue.CODES - {"lab.geo_tools.use"})
    first = body[0]
    assert set(first) == {"code", "module", "label_en", "label_ar"}


def test_roles_list_shows_permissions_and_holders(superuser: User, staff: User) -> None:
    grant(staff, "barcode_engineer")
    body = client_for(superuser).get(ROLES_URL).json()
    assert [r["name_en"] for r in body] == sorted(r["name_en"] for r in body)
    engineer = next(r for r in body if r["key"] == "barcode_engineer")
    assert engineer == {
        "id": Role.objects.get(key="barcode_engineer").pk,
        "key": "barcode_engineer",
        "name_en": "Barcode: engineer",
        "name_ar": "الباركود: مهندس",
        "description": "",
        "is_seeded": True,
        "legacy_key": "bcr:4",
        "permissions": ["barcode.access", "barcode.report.create"],
        "user_count": 1,
    }


# --- Creating and editing roles -------------------------------------------------


def test_superuser_creates_a_custom_role(superuser: User) -> None:
    response = client_for(superuser).post(
        ROLES_URL,
        {
            "name_en": "Night shift",
            "name_ar": "الوردية الليلية",
            "permissions": ["lab.samples.manage", "lab.access"],
        },
        format="json",
    )
    assert response.status_code == 201
    body = response.json()
    assert body["key"] is None
    assert body["is_seeded"] is False
    assert body["permissions"] == ["lab.access", "lab.samples.manage"]
    assert body["user_count"] == 0


def test_unknown_or_inactive_codes_are_rejected(superuser: User) -> None:
    Permission.objects.filter(code="lab.geo_tools.use").update(is_active=False)
    for code in ("no.such.code", "lab.geo_tools.use"):
        response = client_for(superuser).post(
            ROLES_URL,
            {"name_en": f"R {code}", "name_ar": f"د {code}", "permissions": [code]},
            format="json",
        )
        assert field_codes(response, "permissions") == ["unknown_permission"]


def test_role_names_are_unique(superuser: User) -> None:
    response = client_for(superuser).post(
        ROLES_URL,
        {"name_en": "Driller", "name_ar": "جديد", "permissions": ["lab.access"]},
        format="json",
    )
    assert "unique" in field_codes(response, "name_en")


def test_superuser_edits_a_seeded_role(superuser: User) -> None:
    role = Role.objects.get(key="barcode_accountant")
    response = client_for(superuser).patch(
        role_url(role),
        {"name_en": "Accounts", "permissions": ["barcode.access"]},
        format="json",
    )
    assert response.status_code == 200
    role.refresh_from_db()
    assert role.name_en == "Accounts"
    assert role.key == "barcode_accountant"  # the key never changes
    assert list(role.permissions.values_list("code", flat=True)) == ["barcode.access"]


def test_key_seeded_flag_and_legacy_key_are_read_only(superuser: User) -> None:
    role = Role.objects.get(key="barcode_engineer")
    client_for(superuser).patch(
        role_url(role),
        {"key": "x", "is_seeded": False, "legacy_key": "bcr:0"},
        format="json",
    )
    role.refresh_from_db()
    assert (role.key, role.is_seeded, role.legacy_key) == (
        "barcode_engineer",
        True,
        "bcr:4",
    )


# --- No escalation (D-050) ------------------------------------------------------


def test_delegate_can_grant_codes_they_hold(delegate: User) -> None:
    response = client_for(delegate).post(
        ROLES_URL,
        {
            "name_en": "Report clerk",
            "name_ar": "كاتب التقارير",
            "permissions": ["barcode.access", "barcode.report.create"],
        },
        format="json",
    )
    assert response.status_code == 201


def test_delegate_cannot_grant_codes_they_lack(delegate: User) -> None:
    response = client_for(delegate).post(
        ROLES_URL,
        {
            "name_en": "Sneaky",
            "name_ar": "متسلل",
            "permissions": ["barcode.access", "barcode.report.final_approve"],
        },
        format="json",
    )
    assert field_codes(response, "permissions") == ["permission_not_held"]
    assert not Role.objects.filter(name_en="Sneaky").exists()


def test_delegate_cannot_edit_or_delete_a_role_beyond_their_codes(
    delegate: User,
) -> None:
    stronger = make_role("Stronger", "barcode.access", "barcode.report.final_approve")
    client = client_for(delegate)

    edit = client.patch(role_url(stronger), {"name_en": "Weaker"}, format="json")
    assert edit.status_code == 403
    assert edit.json()["code"] == "permission_not_held"

    delete = client.delete(role_url(stronger))
    assert delete.status_code == 403
    assert Role.objects.filter(pk=stronger.pk).exists()


def test_delegate_cannot_assign_a_role_beyond_their_codes(
    delegate: User, staff: User
) -> None:
    final = Role.objects.get(key="barcode_final_approver")
    response = client_for(delegate).put(
        user_roles_url(staff), {"roles": [final.pk]}, format="json"
    )
    assert field_codes(response, "roles") == ["permission_not_held"]
    assert not RoleAssignment.objects.filter(user=staff).exists()


def test_delegate_cannot_remove_a_role_beyond_their_codes(
    delegate: User, staff: User
) -> None:
    grant(staff, "barcode_final_approver")
    response = client_for(delegate).put(
        user_roles_url(staff), {"roles": []}, format="json"
    )
    assert field_codes(response, "roles") == ["permission_not_held"]
    assert RoleAssignment.objects.filter(user=staff).count() == 1


def test_delegate_cannot_change_a_superuser(delegate: User, superuser: User) -> None:
    response = client_for(delegate).put(
        user_roles_url(superuser), {"roles": []}, format="json"
    )
    assert response.status_code == 403
    assert response.json()["code"] == "superuser_protected"


# --- Assigning roles ------------------------------------------------------------


def test_assigning_roles_replaces_the_users_set(superuser: User, staff: User) -> None:
    grant(staff, "lab_access")
    engineer = Role.objects.get(key="barcode_engineer")
    writer = Role.objects.get(key="soil_writer")
    client = client_for(superuser)

    response = client.put(
        user_roles_url(staff), {"roles": [engineer.pk, writer.pk]}, format="json"
    )
    assert response.status_code == 200
    assert sorted(response.json()["roles"]) == sorted([engineer.pk, writer.pk])
    assert set(
        RoleAssignment.objects.filter(user=staff).values_list("role__key", flat=True)
    ) == {"barcode_engineer", "soil_writer"}

    assignment = RoleAssignment.objects.get(user=staff, role=engineer)
    assert assignment.assigned_by == superuser

    got = client.get(user_roles_url(staff)).json()
    assert sorted(got["roles"]) == sorted([engineer.pk, writer.pk])


def test_unknown_role_ids_are_rejected(superuser: User, staff: User) -> None:
    response = client_for(superuser).put(
        user_roles_url(staff), {"roles": [999_999]}, format="json"
    )
    assert response.status_code == 400
    assert "roles" in response.json()["fields"]


def test_unknown_user_is_not_found(superuser: User) -> None:
    response = client_for(superuser).get("/api/v1/access/users/999999/roles/")
    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


def test_role_changes_apply_on_the_next_request(superuser: User, staff: User) -> None:
    staff_client = client_for(staff)
    assert staff_client.get("/api/v1/auth/me/").json()["permissions"] == []
    client_for(superuser).put(
        user_roles_url(staff),
        {"roles": [Role.objects.get(key="lab_access").pk]},
        format="json",
    )
    assert staff_client.get("/api/v1/auth/me/").json()["permissions"] == ["lab.access"]


# --- Deleting roles (D-051) -----------------------------------------------------


def test_seeded_roles_cannot_be_deleted(superuser: User) -> None:
    role = Role.objects.get(key="driller")
    response = client_for(superuser).delete(role_url(role))
    assert response.status_code == 409
    assert response.json()["code"] == "role_seeded"


def test_a_role_in_use_cannot_be_deleted(superuser: User, staff: User) -> None:
    role = make_role("Temporary", "lab.access")
    RoleAssignment.objects.create(user=staff, role=role)
    response = client_for(superuser).delete(role_url(role))
    assert response.status_code == 409
    assert response.json()["code"] == "role_in_use"


def test_an_unused_custom_role_is_deleted(superuser: User) -> None:
    role = make_role("Temporary", "lab.access")
    assert client_for(superuser).delete(role_url(role)).status_code == 204
    assert not Role.objects.filter(pk=role.pk).exists()
