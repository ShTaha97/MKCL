"""Shared fixtures for the samples tests (Phase 9). People hold seeded roles:
the field technician runs tests, contracts & distribution is the engineer."""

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
PDF = b"%PDF-1.4\n" + b"\x00" * 100
URL = "/api/v1/samples/"


@pytest.fixture(autouse=True)
def _memory_files() -> Iterator[None]:
    with override_settings(STORAGES=MEMORY_STORAGES):
        yield


def person(username: str, *roles: str) -> User:
    user = User.objects.create_user(username, display_name=f"{username} تجريبي")
    grant(user, *roles)
    return user


@pytest.fixture
def engineer() -> User:
    return person("ashraf", "contracts_distribution")


@pytest.fixture
def tech() -> User:
    return person("field1", "field_technician")


@pytest.fixture
def customer(engineer: User) -> Customer:
    return master.create_customer(
        engineer, {"kind": "individual", "name": "عميل تجريبي", "mobile": "0550000002"}
    )


def api(user: User) -> APIClient:
    return client_for(user)


def image(user: User) -> StoredFile:
    return files.store_bytes(PNG, name="photo.png", kind="image", user=user)


def pdf(user: User) -> StoredFile:
    return files.store_bytes(PDF, name="result.pdf", kind="pdf", user=user)


def ok(response: Any, code: int = 200) -> Any:
    assert response.status_code == code, response.json()
    return response.json()
