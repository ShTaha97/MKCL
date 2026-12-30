"""P4-T01 / D-115: the verification-page photos admin. Written first.

/api/v1/verify/photos/            GET list, POST {file, alt?, is_active?}
/api/v1/verify/photos/<id>/       PATCH {alt?, is_active?}, DELETE
/api/v1/verify/photos/order/      POST {ids: [every photo id, in order]}
/api/v1/verify/photos/<id>/image/ GET: public for active photos, managers see all

Everything but the image needs barcode.verify_photos.manage.
"""

import pytest
from rest_framework.test import APIClient

from apps.access.models import RoleAssignment
from apps.access.tests.conftest import client_for, make_role
from apps.accounts.models import User
from apps.barcode.tests.pdfs import make_pdf
from apps.core import files
from apps.core.models import AuditEvent, FileKind, StoredFile
from apps.verify.models import VerifyPhoto

pytestmark = pytest.mark.django_db

BASE = "/api/v1/verify/photos/"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x01" * 64


@pytest.fixture
def keeper() -> User:
    user = User.objects.create_user("keeper", display_name="keeper")
    role = make_role("Photo keeper", "barcode.verify_photos.manage")
    RoleAssignment.objects.create(user=user, role=role)
    return user


def image(user: User | None, data: bytes = PNG) -> StoredFile:
    return files.store_bytes(data, name="lab.png", kind=FileKind.IMAGE, user=user)


def add(client: APIClient, user: User, alt: str = "") -> dict[str, object]:
    response = client.post(
        BASE, {"file": str(image(user).pk), "alt": alt}, format="json"
    )
    assert response.status_code == 201, response.content
    body: dict[str, object] = response.json()
    return body


def test_the_photos_need_the_permission(outsider: User) -> None:
    client = client_for(outsider)
    assert client.get(BASE).status_code == 403
    assert client.post(BASE, {}, format="json").status_code == 403
    assert APIClient().get(BASE).status_code in (401, 403)


def test_a_photo_is_added_at_the_end_and_audited(keeper: User) -> None:
    client = client_for(keeper)
    first = add(client, keeper, "  مبنى   الشركة ")
    second = add(client, keeper)

    assert first["alt"] == "مبنى الشركة"
    assert first["is_active"] is True
    assert (first["position"], second["position"]) == (1, 2)
    assert first["url"] == f"/api/v1/verify/photos/{first['id']}/image/"
    assert [p["id"] for p in client.get(BASE).json()] == [first["id"], second["id"]]
    assert AuditEvent.objects.filter(action="verify.photo.created").count() == 2


def test_only_the_callers_own_unused_image_upload_is_accepted(
    keeper: User, outsider: User
) -> None:
    client = client_for(keeper)
    pdf = files.store_bytes(make_pdf(), name="r.pdf", kind=FileKind.PDF, user=keeper)
    for stored in (pdf, image(outsider)):
        response = client.post(BASE, {"file": str(stored.pk)}, format="json")
        assert response.status_code == 400
        assert response.json()["fields"]["file"][0]["code"] == "file_not_usable"

    used = image(keeper)
    assert client.post(BASE, {"file": str(used.pk)}, format="json").status_code == 201
    again = client.post(BASE, {"file": str(used.pk)}, format="json")
    assert again.status_code == 400


def test_a_photo_can_be_hidden_described_and_deleted(keeper: User) -> None:
    client = client_for(keeper)
    created = add(client, keeper)
    url = f"{BASE}{created['id']}/"

    changed = client.patch(url, {"alt": "المختبر", "is_active": False}, format="json")
    assert changed.status_code == 200
    assert changed.json()["alt"] == "المختبر"
    assert changed.json()["is_active"] is False

    assert client.delete(url).status_code == 204
    assert not VerifyPhoto.objects.exists()
    # The stored file itself is never deleted.
    assert StoredFile.objects.count() == 1
    actions = set(AuditEvent.objects.values_list("action", flat=True))
    assert {"verify.photo.updated", "verify.photo.deleted"} <= actions


def test_the_order_names_every_photo_once(keeper: User) -> None:
    client = client_for(keeper)
    ids = [add(client, keeper)["id"] for _ in range(3)]

    reordered = client.post(f"{BASE}order/", {"ids": ids[::-1]}, format="json")
    assert reordered.status_code == 200
    assert [p["id"] for p in reordered.json()] == ids[::-1]
    assert [p["position"] for p in reordered.json()] == [1, 2, 3]
    assert AuditEvent.objects.filter(action="verify.photo.reordered").count() == 1

    for wrong in (ids[:2], [*ids, ids[0]], [*ids[:2], 999]):
        response = client.post(f"{BASE}order/", {"ids": wrong}, format="json")
        assert response.status_code == 400
        assert response.json()["fields"]["ids"][0]["code"] == "order_mismatch"


def test_the_image_is_public_only_while_active(keeper: User) -> None:
    client = client_for(keeper)
    created = add(client, keeper)
    url = f"{BASE}{created['id']}/image/"

    shown = APIClient().get(url)
    assert shown.status_code == 200
    assert shown["Content-Type"] == "image/png"
    assert "no-store" in shown["Cache-Control"]
    assert shown.getvalue() == PNG

    client.patch(f"{BASE}{created['id']}/", {"is_active": False}, format="json")
    assert APIClient().get(url).status_code == 404
    assert client.get(url).status_code == 200
    assert APIClient().get(f"{BASE}999/image/").status_code == 404
