"""Shared fixtures for the concrete tests (Phase 11).

People hold the seeded roles: the concrete officer does every concrete step;
the stage roles each do one; the lab executive gives final approval.
Customers are made up.
"""

import uuid
from collections.abc import Iterator
from typing import Any

import pytest
from django.test import override_settings
from rest_framework.test import APIClient

from apps.access.tests.conftest import client_for, grant
from apps.accounts.models import User
from apps.core import files
from apps.core.models import StoredFile
from apps.master import services as master
from apps.master.models import Customer

MEMORY_STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 100
URL = "/api/v1/concrete/pours/"
GOLDEN = {"weight": "12500", "diameter": "150", "length": "300", "load": "600"}


@pytest.fixture(autouse=True)
def _memory_files() -> Iterator[None]:
    with override_settings(STORAGES=MEMORY_STORAGES):
        yield


def person(username: str, *roles: str) -> User:
    user = User.objects.create_user(username, display_name=f"{username} تجريبي")
    grant(user, *roles)
    return user


@pytest.fixture
def officer() -> User:
    return person("officer", "concrete_officer")


@pytest.fixture
def executive() -> User:
    return person("exec", "lab_executive")


@pytest.fixture
def customer(officer: User) -> Customer:
    admin = User.objects.create_superuser("root")
    return master.create_customer(
        admin, {"kind": "company", "name": "مقاول تجريبي", "mobile": "0550000002"}
    )


def api(user: User) -> APIClient:
    return client_for(user)


def ok(response: Any, code: int = 200) -> Any:
    assert response.status_code == code, response.json()
    return response.json()


def image(user: User) -> str:
    stored: StoredFile = files.store_bytes(
        PNG, name="photo.png", kind="image", user=user
    )
    return str(stored.pk)


def post(user: User, path: str, data: Any = None, code: int = 200, **kw: Any) -> Any:
    return ok(api(user).post(path, data or {}, format="json", **kw), code)


def new_pour(user: User, customer: Customer, **extra: Any) -> dict[str, Any]:
    data = {
        "customer": customer.pk,
        "project_text": "عمارة تجريبية",
        "pour_location": "سقف الدور الأول",
        "strength": "C-35",
        "cement_type": "OPC",
        **extra,
    }
    body: dict[str, Any] = post(user, URL, data, 201)
    return body


def coded(officer: User, customer: Customer, cylinders: str = "2") -> dict[str, Any]:
    """A pour taken through distribution, execution, receipt and coding."""
    pour = new_pour(officer, customer)
    at = f"{URL}{pour['id']}/"
    post(officer, f"{at}distribute/", {"technician": officer.pk, "planned_count": 2})
    post(
        officer,
        f"{at}execute/",
        {
            "loads": [{"mixer": "M1", "slump": "100", "cylinders": cylinders}],
            "photos": [image(officer)],
        },
    )
    post(officer, f"{at}assign-receiver/", {"receiver": officer.pk})
    post(officer, f"{at}deliver/", {"photos": [image(officer)]})
    body: dict[str, Any] = post(
        officer,
        f"{at}code/",
        {
            "path": "cc",
            "labels_match": True,
            "intact": True,
            "photos": [image(officer)],
        },
    )
    return body


def in_tank(officer: User, customer: Customer) -> dict[str, Any]:
    pour = coded(officer, customer)
    body: dict[str, Any] = post(
        officer, f"{URL}{pour['id']}/tank/", {"photos": [image(officer)]}
    )
    return body


def crush_photos(user: User) -> dict[str, str]:
    return {"machine": image(user), "weight": image(user), "size": image(user)}


def extracted(officer: User, pour_id: int, age: int = 7) -> None:
    at = f"{URL}{pour_id}/ages/{age}/"
    post(officer, f"{at}early/", {"reason": "طلب العميل"})
    post(officer, f"{at}extract/", {"photos": [image(officer)]})


def results(user: User, pour_id: int, sid: str = "S1", age: int = 7, **row: Any) -> Any:
    data = {
        "rows": [
            {"sid": sid, **GOLDEN, "fracture": 3, "photos": crush_photos(user), **row}
        ]
    }
    return post(user, f"{URL}{pour_id}/ages/{age}/results/", data)


def fresh_uuid() -> str:
    return str(uuid.uuid4())
