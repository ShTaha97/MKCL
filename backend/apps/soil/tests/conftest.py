"""Shared fixtures for the soil tests (Phase 6).

People hold the seeded roles (D-047): registrar «التربة: تسجيل المشاريع»,
scheduler «الجدولة والتوزيع», driller, reviewer, executive, writer.
Customers and plots are made through the master services, never real data.
"""

import datetime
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
from apps.soil import dispatch
from apps.soil.models import Rig, SoilProject

MEMORY_STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 100
PDF = b"%PDF-1.4\n" + b"0" * 100
URL = "/api/v1/soil/"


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
def scheduler() -> User:
    return person("yahya", "soil_scheduling", "soil_review")


@pytest.fixture
def driller() -> User:
    return person("driller", "driller")


@pytest.fixture
def reviewer() -> User:
    return person("ibrahim", "soil_review")


@pytest.fixture
def executive() -> User:
    return person("exec", "lab_executive")


@pytest.fixture
def writer() -> User:
    return person("writer", "soil_writer")


@pytest.fixture
def customer(registrar: User) -> Customer:
    return master.create_customer(
        registrar, {"kind": "individual", "name": "عميل تجريبي", "mobile": "0550000001"}
    )


@pytest.fixture
def rigs(scheduler: User) -> list[Rig]:
    return [
        dispatch.save_rig(scheduler, {"name": f"حفارة {n}", "order": n}) for n in (1, 2)
    ]


def api(user: User) -> APIClient:
    return client_for(user)


def form(customer: Customer, **extra: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "customer": customer.pk,
        "district": "حي تجريبي",
        "plan": "مخطط 1031",
        "plot_number": "12",
        "pay_status": "paid",
        "price": "1600.00",
        "location": "24.467200, 39.611100",
    }
    data.update(extra)
    return data


def register(user: User, customer: Customer, **extra: Any) -> dict[str, Any]:
    response = api(user).post(f"{URL}projects/", form(customer, **extra), format="json")
    assert response.status_code == 201, response.json()
    body: dict[str, Any] = response.json()
    return body


def image(user: User) -> StoredFile:
    return files.store_bytes(PNG, name="photo.png", kind="image", user=user)


def pdf(user: User) -> StoredFile:
    return files.store_bytes(PDF, name="deed.pdf", kind="pdf", user=user)


def tomorrow() -> datetime.date:
    return dispatch.tomorrow()


def project(pk: int) -> SoilProject:
    return SoilProject.objects.get(pk=pk)
