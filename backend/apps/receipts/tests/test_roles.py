"""D-143 #3, #4: who may register, distribute, decide, visit and approve."""

import pytest

from apps.access.seed import SEEDED_ROLES
from apps.receipts import services

from .conftest import person


def holders(code: str) -> set[str]:
    return {role.key for role in SEEDED_ROLES if code in role.permissions}


def test_the_receipt_rights_of_the_seeded_roles() -> None:
    assert holders("lab.receipts.register") == {
        "soil_registration",
        "soil_scheduling",
        "soil_review",
        "lab_manager",
        "contracts_distribution",
    }
    assert holders("lab.receipts.manage") == {"lab_manager", "contracts_distribution"}
    assert "lab_executive" in holders("lab.receipts.view")
    assert "receipt_technician" in holders("lab.receipts.perform")
    assert "lab.money.view" not in next(
        role.permissions for role in SEEDED_ROLES if role.key == "receipt_technician"
    )


@pytest.mark.django_db
def test_distributors_are_not_technicians() -> None:
    tech = person("tech", "receipt_technician")
    person("manager", "lab_manager")
    gone = person("gone", "receipt_technician")
    gone.is_active = False
    gone.save()
    assert list(services.technicians()) == [tech]
