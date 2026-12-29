"""Shared fixtures for the compaction tests (Phase 10).

People hold the seeded roles: the lab manager registers, pays and checks; the
compaction & field lead tests in the field; the lab executive approves.
Customers are made up.
"""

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
URL = "/api/v1/compaction/"


@pytest.fixture(autouse=True)
def _memory_files() -> Iterator[None]:
    with override_settings(STORAGES=MEMORY_STORAGES):
        yield


def person(username: str, *roles: str) -> User:
    user = User.objects.create_user(username, display_name=f"{username} تجريبي")
    grant(user, *roles)
    return user


@pytest.fixture
def manager() -> User:
    return person("ashraf", "lab_manager")


@pytest.fixture
def tech() -> User:
    return person("field1", "compaction_field_lead")


@pytest.fixture
def executive() -> User:
    return person("exec", "lab_executive")


def api(user: User) -> APIClient:
    return client_for(user)


@pytest.fixture
def customer(manager: User) -> Customer:
    return master.create_customer(
        manager, {"kind": "individual", "name": "عميل تجريبي", "mobile": "0550000001"}
    )


def image(user: User) -> StoredFile:
    return files.store_bytes(PNG, name="photo.png", kind="image", user=user)


def ok(response: Any, code: int = 200) -> Any:
    assert response.status_code == code, response.json()
    return response.json()


def post(user: User, path: str, data: Any = None, code: int = 200) -> Any:
    return ok(api(user).post(f"{URL}{path}", data or {}, format="json"), code)
