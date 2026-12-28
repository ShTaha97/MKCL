"""Lab people hold the seeded roles (docs/permissions.md, D-047)."""

import pytest

from apps.access.tests.conftest import grant
from apps.accounts.models import User


def person(username: str, *roles: str) -> User:
    user = User.objects.create_user(username, display_name=f"{username} تجريبي")
    grant(user, *roles)
    return user


@pytest.fixture
def manager() -> User:
    return person("labmgr", "lab_manager")


@pytest.fixture
def registrar() -> User:
    return person("babli", "soil_registration")


@pytest.fixture
def driller() -> User:
    return person("driller", "driller")


@pytest.fixture
def concrete() -> User:
    return person("concrete", "concrete_officer")


@pytest.fixture
def executive() -> User:
    return person("exec", "lab_executive")


@pytest.fixture
def outsider() -> User:
    return person("bc", "barcode_engineer")
