"""P5-T05: lab settings (typed key/value) and templates."""

from typing import Any

import pytest
from django.test import override_settings

from apps.access.tests.conftest import client_for
from apps.accounts.models import User
from apps.core import files
from apps.core.models import AuditEvent
from apps.lab import labsettings

pytestmark = pytest.mark.django_db

URL = "/api/v1/lab/"
MEMORY = {
    "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
XLSX = b"PK\x03\x04" + b"0" * 50


def _streamed(response: Any) -> bytes:
    return b"".join(response.streaming_content)


def values(body: list[dict[str, Any]]) -> dict[str, Any]:
    return {row["key"]: row["value"] for row in body}


def test_defaults_follow_the_spec(driller: User) -> None:
    body = client_for(driller).get(f"{URL}settings/").json()
    current = values(body)
    assert current["stamp.size_pt"] == 60
    assert current["stamp.pages"] == "first"
    assert current["stamp.position"] == "bottom-left"
    assert current["receipts.cutoff_hour"] == 11
    assert labsettings.value("receipts.tolerance_m") == 0.05


def test_update_and_audit(manager: User, driller: User) -> None:
    api = client_for(manager)
    response = api.patch(
        f"{URL}settings/",
        {
            "values": {
                "stamp.size_pt": 72,
                "receipts.skip_friday": False,
                "letters.manager_name": " م. تجريبي ",
            }
        },
        format="json",
    )
    assert response.status_code == 200
    current = values(response.json())
    assert current["stamp.size_pt"] == 72
    assert current["receipts.skip_friday"] is False
    assert current["letters.manager_name"] == "م. تجريبي"
    event = AuditEvent.objects.get(action="lab.settings.updated")
    assert event.before == {
        "letters.manager_name": "",
        "receipts.skip_friday": True,
        "stamp.size_pt": 60,
    }
    api.patch(f"{URL}settings/", {"values": {"stamp.size_pt": 72}}, format="json")
    assert AuditEvent.objects.filter(action="lab.settings.updated").count() == 1
    denied = client_for(driller).patch(
        f"{URL}settings/", {"values": {"stamp.size_pt": 70}}, format="json"
    )
    assert denied.status_code == 403


@pytest.mark.parametrize(
    ("key", "value", "code"),
    [
        ("nope", 1, "unknown_setting"),
        ("stamp.size_pt", 10, "out_of_range"),
        ("stamp.size_pt", 60.5, "invalid"),
        ("stamp.size_pt", "60", "invalid"),
        ("stamp.size_pt", True, "invalid"),
        ("stamp.pages", "middle", "invalid_choice"),
        ("receipts.skip_friday", "yes", "invalid"),
        ("letters.manager_name", "x" * 151, "invalid"),
        ("letters.manager_name", 5, "invalid"),
        ("receipts.tolerance_m", 2, "out_of_range"),
    ],
)
def test_invalid_values(manager: User, key: str, value: Any, code: str) -> None:
    response = client_for(manager).patch(
        f"{URL}settings/", {"values": {key: value}}, format="json"
    )
    assert response.status_code == 400
    assert response.json()["fields"][key][0]["code"] == code


def test_decimal_settings_accept_whole_numbers(manager: User) -> None:
    response = client_for(manager).patch(
        f"{URL}settings/", {"values": {"receipts.max_spread_m": 1}}, format="json"
    )
    assert values(response.json())["receipts.max_spread_m"] == 1.0


@override_settings(STORAGES=MEMORY)
def test_templates(manager: User, driller: User) -> None:
    api = client_for(manager)
    sheet = files.store_bytes(XLSX, name="calc.xlsx", kind="xlsx", user=manager)
    response = api.post(
        f"{URL}templates/",
        {"name": "قالب تجريبي", "notes": "", "file": str(sheet.pk)},
        format="json",
    )
    assert response.status_code == 201
    template = response.json()
    assert template["file_name"] == "calc.xlsx"
    assert template["kind"] == "xlsx"
    again = api.post(
        f"{URL}templates/", {"name": "مكرر", "file": str(sheet.pk)}, format="json"
    )
    assert again.json()["fields"]["file"][0]["code"] == "file_not_usable"
    image = files.store_bytes(
        b"\x89PNG\r\n\x1a\n0", name="a.png", kind="image", user=manager
    )
    wrong = api.post(
        f"{URL}templates/", {"name": "صورة", "file": str(image.pk)}, format="json"
    )
    assert wrong.status_code == 400

    assert [row["id"] for row in api.get(f"{URL}templates/").json()] == [template["id"]]
    download = api.get(f"{URL}templates/{template['id']}/download/")
    assert download.status_code == 200
    assert _streamed(download) == XLSX
    assert client_for(driller).get(f"{URL}templates/").status_code == 403

    assert api.delete(f"{URL}templates/{template['id']}/").status_code == 204
    assert api.get(f"{URL}templates/").json() == []
    actions = set(AuditEvent.objects.values_list("action", flat=True))
    assert {"lab.template.created", "lab.template.deleted"} <= actions


def test_xlsx_kind_is_detected_by_its_bytes() -> None:
    assert files.detect_content_type(XLSX, "xlsx") == files.XLSX_CONTENT_TYPE
    assert files.detect_content_type(b"%PDF-", "xlsx") is None
