"""Shared fixtures for the settlement tests (P7-T02).

People hold the seeded roles (D-047):
- reviewer: "Soil: review", which holds lab.soil.calculate (the old canCalc);
- manager: "Lab manager";
- writer: "Soil: report writer", who may read but not calculate;
- driller: no lab.soil.view at all.
"""

from collections.abc import Iterator

import pytest
from django.test import override_settings

from apps.access.tests.conftest import grant
from apps.accounts.models import User

MEMORY_STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}


@pytest.fixture(autouse=True)
def _memory_files() -> Iterator[None]:
    with override_settings(STORAGES=MEMORY_STORAGES):
        yield


def person(username: str, *roles: str) -> User:
    user = User.objects.create_user(username, display_name=username)
    grant(user, *roles)
    return user


@pytest.fixture
def reviewer() -> User:
    return person("reviewer", "soil_review")


@pytest.fixture
def manager() -> User:
    return person("labmgr", "lab_manager")


@pytest.fixture
def writer() -> User:
    return person("writer", "soil_writer")


@pytest.fixture
def driller() -> User:
    return person("driller", "driller")
