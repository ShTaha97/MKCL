"""Shared fixtures for the level-receipt tests (Phase 8).

People hold the seeded roles (D-143 #3): the soil registrar registers, the
contracts & distribution role distributes and decides, the receipt technician
visits, the lab executive approves. Customers and projects are made up.
"""

from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import pytest
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.access.tests.conftest import client_for, grant
from apps.accounts.models import User
from apps.core import files
from apps.core.models import StoredFile
from apps.master import services as master
from apps.master.models import Customer
from apps.receipts.models import LevelReceipt, PhotoSlot
from apps.soil.models import Recommendations, SoilProject

MEMORY_STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 100
URL = "/api/v1/receipts/"


@pytest.fixture(autouse=True)
def _memory_files() -> Iterator[None]:
    with override_settings(STORAGES=MEMORY_STORAGES):
        yield


def person(username: str, *roles: str) -> User:
    user = User.objects.create_user(username, display_name=f"{username} تجريبي")
    grant(user, *roles)
    return user


@pytest.fixture
def registrar() -> User:
    return person("babli", "soil_registration")


@pytest.fixture
def distributor() -> User:
    return person("ashraf", "contracts_distribution")


@pytest.fixture
def tech() -> User:
    return person("tech1", "receipt_technician")


@pytest.fixture
def tech2() -> User:
    return person("tech2", "receipt_technician")


@pytest.fixture
def executive() -> User:
    return person("exec", "lab_executive")


def api(user: User) -> APIClient:
    return client_for(user)


@pytest.fixture
def customer(registrar: User) -> Customer:
    return master.create_customer(
        registrar, {"kind": "individual", "name": "عميل تجريبي", "mobile": "0550000001"}
    )


def soil_project(
    customer: Customer, *, mg: str = "MG-7001", base: str = "soil", recs: bool = True
) -> SoilProject:
    project = SoilProject.objects.create(
        mg=mg,
        customer=customer,
        district="العزيزية",
        plan="1031",
        plot_number="12",
    )
    if recs:
        Recommendations.objects.create(
            soil_project=project,
            depth=Decimal("2.50"),
            bearing=Decimal("2.25"),
            excavation=Decimal("2.50"),
            base=base,
        )
    return project


def image(user: User) -> StoredFile:
    return files.store_bytes(PNG, name="photo.png", kind="image", user=user)


def ok(response: Any, code: int = 200) -> Any:
    """The JSON body of a response with this status."""
    assert response.status_code == code, response.json()
    return response.json()


def register(user: User, **data: Any) -> dict[str, Any]:
    body: dict[str, Any] = ok(api(user).post(URL, data, format="json"), 201)
    return body


def external(**extra: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "summary_source": "external",
        "kind": "level",
        "client_name": "شركة البناء",
        "phone": "0551111111",
        "plot_number": "45",
        "plan": "2200",
        "district": "قباء",
        "report_ref": "R-77",
        "office_name": "مكتب آخر",
        "depth": "2.00",
        "bearing": "2.00",
        "base": "soil",
    }
    data.update(extra)
    return data


def assigned(distributor: User, tech: User, user: User, **data: Any) -> dict[str, Any]:
    """A request registered by `user`, confirmed, due today and assigned."""
    body = register(user, **data)
    receipt = LevelReceipt.objects.get(pk=body["id"])
    if not receipt.summary_confirmed:
        ok(api(distributor).post(f"{URL}{receipt.pk}/confirm-summary/"))
    today = timezone.localdate().isoformat()
    ok(api(distributor).post(f"{URL}{receipt.pk}/schedule/", {"day": today}))
    ok(api(distributor).post(f"{URL}{receipt.pk}/assign/", {"technician": tech.pk}))
    return body


def photograph(tech: User, receipt_id: int, slots: list[str] | None = None) -> None:
    for slot in slots if slots is not None else PhotoSlot.values:
        ok(
            api(tech).post(
                f"{URL}{receipt_id}/photos/",
                {"slot": slot, "file": str(image(tech).pk)},
                format="json",
            ),
            201,
        )


def visit(
    tech: User,
    receipt_id: int,
    readings: tuple[str, str, str, str] = ("2.50", "2.50", "2.50", "2.50"),
    *,
    bottom: str = "natural",
    code: int = 200,
    **extra: Any,
) -> dict[str, Any]:
    data: dict[str, Any] = {
        "readings": dict(zip("NSEW", readings, strict=True)),
        "street": "N",
        "bottom": bottom,
        **extra,
    }
    response = api(tech).post(f"{URL}{receipt_id}/visit/", data, format="json")
    assert response.status_code == code, response.json()
    body: dict[str, Any] = response.json()
    return body
