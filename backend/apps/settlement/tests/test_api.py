"""/api/v1/settlement/ (P7-T02)."""

import io
from typing import Any

import openpyxl
import pytest
from rest_framework.test import APIClient

from apps.access.tests.conftest import client_for
from apps.accounts.models import User
from apps.core import files
from apps.core.models import AuditEvent, FileKind
from apps.settlement.calc import Template
from apps.settlement.models import CalculationSet, Footing, SetFile
from apps.settlement.workbook import template_bytes

pytestmark = pytest.mark.django_db

BASE = "/api/v1/settlement"
SOIL = {
    "reference": "MG-1234",
    "kind": "spread",
    "bearing": 2,
    "es": 17300,
    "depth": 1.5,
    "header_project": "Residential Villa",
    "header_district": "Al Aziziyah",
    "header_client": "Test Client",
}


def create(client: APIClient, **changes: Any) -> dict[str, Any]:
    body = {**SOIL, "footings": [{"width": 3, "length": 3}], **changes}
    response = client.post(f"{BASE}/sets/", body, format="json")
    assert response.status_code == 201, response.json()
    data: dict[str, Any] = response.json()
    return data


def test_compute_preview_saves_nothing(reviewer: User) -> None:
    body = {
        "kind": "spread",
        "bearing": 2,
        "es": 17300,
        "depth": 1.5,
        "footings": [{"width": 3, "length": 3}, {"width": 2, "length": 1}],
    }
    response = client_for(reviewer).post(f"{BASE}/compute/", body, format="json")
    assert response.status_code == 200
    first, second = response.json()["footings"]
    assert round(first["settlement"], 2) == 18.70
    assert first["template"] == "spread"
    assert first["thickness_default"] is True
    assert (second["width"], second["length"]) == (1, 2)  # B is the smaller side
    assert not CalculationSet.objects.exists()


def test_compute_rock_defaults(reviewer: User) -> None:
    body = {"kind": "rock", "footings": [{"width": 3, "length": 3}]}
    response = client_for(reviewer).post(f"{BASE}/compute/", body, format="json")
    (result,) = response.json()["footings"]
    assert round(result["settlement"], 2) == 1.39
    assert result["em"] == 625


def test_compute_reports_missing_inputs(reviewer: User) -> None:
    body = {"kind": "rigid", "es": 17300, "footings": [{"width": 3, "length": 3}]}
    response = client_for(reviewer).post(f"{BASE}/compute/", body, format="json")
    (result,) = response.json()["footings"]
    assert result["settlement"] is None
    assert result["error"] == "inputs_missing"


def test_create_set_computes_its_footings(reviewer: User) -> None:
    data = create(
        client_for(reviewer),
        water_depth=2.5,
        tag="Block_A",
        footings=[{"width": 3, "length": 3}, {"width": 3, "length": 3}],
    )
    assert data["template"] == "water"
    assert data["case"] == "spread footing with water"
    assert data["tag"] == "Block A"
    assert data["location"] == "Al Aziziyah, Al Madinah Al Munawarah, KSA"
    assert data["header_english"] is True
    (footing,) = data["footings"]  # the duplicate size is dropped
    assert footing["result"]["water_below"] == 1
    assert footing["result"]["water_factor"] == pytest.approx(2 - 1 / 4.5)
    assert footing["settlement"] == pytest.approx(18.7016 * (2 - 1 / 4.5), abs=1e-3)
    assert footing["file_name"] == (
        "MG-1234_Block A_Settlement_B3xL3_spread footing with water.xlsx"
    )
    assert AuditEvent.objects.filter(action="settlement.set.created").count() == 1


def test_changing_inputs_recomputes(reviewer: User) -> None:
    client = client_for(reviewer)
    data = create(client)
    response = client.patch(
        f"{BASE}/sets/{data['id']}/", {"kind": "rigid"}, format="json"
    )
    assert response.status_code == 200
    (footing,) = response.json()["footings"]
    assert footing["result"]["final_cell"] == "B38"
    assert footing["settlement"] == pytest.approx(18.7016 * 0.82, abs=1e-3)
    event = AuditEvent.objects.get(action="settlement.set.updated")
    assert event.before == {"kind": "spread"}


def test_footings_add_change_delete(reviewer: User) -> None:
    client = client_for(reviewer)
    set_id = create(client)["id"]
    added = client.post(
        f"{BASE}/sets/{set_id}/footings/", {"width": 2, "length": 1.5}, format="json"
    )
    assert added.status_code == 201
    assert (added.json()["width"], added.json()["length"]) == (1.5, 2)
    duplicate = client.post(
        f"{BASE}/sets/{set_id}/footings/", {"width": 3, "length": 3}, format="json"
    )
    assert duplicate.status_code == 400
    assert duplicate.json()["fields"]["width"][0]["code"] == "footing_exists"
    footing_id = added.json()["id"]
    changed = client.patch(
        f"{BASE}/sets/{set_id}/footings/{footing_id}/",
        {"width": 1, "length": 1},
        format="json",
    )
    assert changed.json()["file_name"] == "MG-1234_Settlement_B1xL1_spread footing.xlsx"
    deleted = client.delete(f"{BASE}/sets/{set_id}/footings/{footing_id}/")
    assert deleted.status_code == 204
    assert Footing.objects.filter(calc_set_id=set_id).count() == 1


def test_workbook_download(reviewer: User, writer: User) -> None:
    data = create(client_for(reviewer))
    footing_id = data["footings"][0]["id"]
    url = f"{BASE}/sets/{data['id']}/footings/{footing_id}/workbook/"
    response = client_for(writer).get(url)  # reading is enough to download
    assert response.status_code == 200
    assert response["Content-Type"] == files.XLSX_CONTENT_TYPE
    disposition = response["Content-Disposition"]
    assert disposition == (
        'attachment; filename="MG-1234_Settlement_B3xL3_spread footing.xlsx"'
    )
    assert "no-store" in response["Cache-Control"]
    content = response.getvalue()
    sheet = openpyxl.load_workbook(io.BytesIO(content))["SETTLEMENT"]
    assert sheet["B19"].value == 200
    assert sheet["H2"].value == "MG-1234"


def test_arabic_header_blocks_the_download(reviewer: User) -> None:
    data = create(client_for(reviewer), header_client="عميل")
    assert data["header_english"] is False
    url = f"{BASE}/sets/{data['id']}/footings/{data['footings'][0]['id']}/workbook/"
    response = client_for(reviewer).get(url)
    assert response.status_code == 409
    assert response.json()["code"] == "header_not_english"


@pytest.mark.parametrize(
    ("changes", "code"),
    [
        ({"kind": "rock"}, "no_workbook"),
        ({"mode": "manual"}, "no_workbook"),
        ({"es": None}, "inputs_missing"),
    ],
)
def test_no_workbook(reviewer: User, changes: dict[str, Any], code: str) -> None:
    data = create(client_for(reviewer), **changes)
    url = f"{BASE}/sets/{data['id']}/footings/{data['footings'][0]['id']}/workbook/"
    response = client_for(reviewer).get(url)
    assert response.status_code == 409
    assert response.json()["code"] == code


def test_manual_upload(reviewer: User, manager: User) -> None:
    client = client_for(reviewer)
    data = create(client, mode="manual", footings=[])
    stored = files.store_bytes(
        template_bytes(Template.SPREAD),
        name="done.xlsx",
        kind=FileKind.SHEET,
        user=reviewer,
    )
    url = f"{BASE}/sets/{data['id']}/files/"
    response = client.post(url, {"file": str(stored.pk)}, format="json")
    assert response.status_code == 201
    (attached,) = response.json()["files"]
    assert attached["name"] == "done.xlsx"
    again = client_for(manager).post(url, {"file": str(stored.pk)}, format="json")
    assert again.json()["fields"]["file"][0]["code"] == "file_not_usable"

    download = client_for(manager).get(f"{url}{attached['id']}/")
    assert download.status_code == 200
    assert download["Content-Type"] == files.XLSX_CONTENT_TYPE
    removed = client.delete(f"{url}{attached['id']}/")
    assert removed.status_code == 204
    assert not SetFile.objects.exists()
    assert AuditEvent.objects.filter(action="settlement.file.removed").exists()


def test_a_pdf_is_not_a_calculation_file(reviewer: User) -> None:
    data = create(client_for(reviewer))
    stored = files.store_bytes(
        b"%PDF-1.4 test", name="x.pdf", kind=FileKind.PDF, user=reviewer
    )
    response = client_for(reviewer).post(
        f"{BASE}/sets/{data['id']}/files/", {"file": str(stored.pk)}, format="json"
    )
    assert response.status_code == 400


def test_list_and_filter(reviewer: User, writer: User) -> None:
    create(client_for(reviewer))
    create(client_for(reviewer), reference="MG-77")
    response = client_for(writer).get(f"{BASE}/sets/", {"reference": "mg-77"})
    assert response.status_code == 200
    assert [row["reference"] for row in response.json()["results"]] == ["MG-77"]


def test_delete_set(reviewer: User) -> None:
    client = client_for(reviewer)
    data = create(client)
    assert client.delete(f"{BASE}/sets/{data['id']}/").status_code == 204
    assert not CalculationSet.objects.exists()
    assert AuditEvent.objects.filter(action="settlement.set.deleted").exists()


def test_invalid_reference(reviewer: User) -> None:
    response = client_for(reviewer).post(
        f"{BASE}/sets/", {**SOIL, "reference": "1234"}, format="json"
    )
    assert response.status_code == 400


def test_readers_cannot_calculate(writer: User) -> None:
    client = client_for(writer)
    body = {"kind": "spread", "footings": [{"width": 3, "length": 3}]}
    assert client.post(f"{BASE}/compute/", body, format="json").status_code == 403
    assert client.post(f"{BASE}/sets/", SOIL, format="json").status_code == 403
    assert client.get(f"{BASE}/sets/").status_code == 200


def test_people_outside_soil_see_nothing(driller: User) -> None:
    assert client_for(driller).get(f"{BASE}/sets/").status_code == 403


def test_anonymous_is_refused() -> None:
    assert APIClient().get(f"{BASE}/sets/").status_code in {401, 403}


def test_lab_manager_calculates(manager: User) -> None:
    create(client_for(manager))
