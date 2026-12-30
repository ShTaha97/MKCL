"""P5-T02: the intake inbox. Pasted WhatsApp text, AI suggestion confirmed by a
person, "create customer" through the master service. Idempotent create."""

import uuid
from typing import Any

import pytest
from django.core.cache import cache

from apps.access.tests.conftest import client_for
from apps.accounts.models import User
from apps.ai import service as ai
from apps.ai.tests.test_service import KEY, FakeClient, answer
from apps.core import secrets
from apps.core.models import AuditEvent
from apps.lab.models import InboxItem
from apps.master.models import Customer

pytestmark = pytest.mark.django_db

URL = "/api/v1/lab/inbox/"
MESSAGE = (
    "السلام عليكم، عميل تجريبي يطلب دراسة تربة، حي تجريبي، قطعة 12، جوال 0550000000"
)


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> FakeClient:
    cache.clear()
    client = FakeClient()
    monkeypatch.setattr(ai, "_client", lambda api_key, timeout: client)
    return client


def create(user: User, **extra: Any) -> dict[str, Any]:
    response = client_for(user).post(
        URL, {"text": MESSAGE, "sender_name": "مرسل", **extra}, format="json"
    )
    assert response.status_code == 201, response.json()
    body: dict[str, Any] = response.json()
    return body


def test_permission(driller: User, registrar: User) -> None:
    assert client_for(driller).get(URL).status_code == 403
    assert client_for(registrar).get(URL).status_code == 200


def test_create_and_list(registrar: User) -> None:
    body = create(registrar, is_trial=True)
    assert body["status"] == "new"
    assert body["suggestion"] is None
    assert body["is_trial"] is True
    listed = client_for(registrar).get(URL).json()["results"]
    assert [item["id"] for item in listed] == [body["id"]]
    assert client_for(registrar).get(f"{URL}?status=handled").json()["results"] == []
    assert client_for(registrar).get(f"{URL}{body['id']}/").json()["text"] == MESSAGE


def test_create_is_idempotent(registrar: User) -> None:
    key = str(uuid.uuid4())
    api = client_for(registrar)
    first = api.post(URL, {"text": "a"}, format="json", HTTP_IDEMPOTENCY_KEY=key)
    second = api.post(URL, {"text": "a"}, format="json", HTTP_IDEMPOTENCY_KEY=key)
    assert (first.status_code, second.status_code) == (201, 200)
    assert first.json()["id"] == second.json()["id"]
    third = api.post(URL, {"text": "a", "client_uuid": key}, format="json")
    assert third.json()["id"] == first.json()["id"]
    assert InboxItem.objects.count() == 1
    bad = api.post(URL, {"text": "a"}, format="json", HTTP_IDEMPOTENCY_KEY="nope")
    assert bad.status_code == 400
    assert bad.json()["fields"]["client_uuid"][0]["code"] == "invalid_client_uuid"


def test_extract_with_ai_then_confirm(registrar: User, fake: FakeClient) -> None:
    body = create(registrar)
    url = f"{URL}{body['id']}/"
    response = client_for(registrar).post(f"{url}extract/")
    assert response.status_code == 409
    assert response.json()["code"] == "ai_not_configured"

    secrets.set_secret(ai.KEY_NAME, KEY, actor=registrar)
    fake.response = answer(
        {name: "" for name in ai.INTAKE_FIELDS}
        | {"customer_name": "عميل تجريبي", "mobile": "0550000000", "plot": "12"}
    )
    response = client_for(registrar).post(f"{url}extract/")
    assert response.status_code == 200
    suggestion = response.json()["suggestion"]
    assert suggestion["customer_name"] == "عميل تجريبي"
    assert response.json()["suggested_by_ai"] is True
    event = AuditEvent.objects.get(action="lab.inbox.extracted")
    assert event.meta == {"filled": ["customer_name", "mobile", "plot"]}

    response = client_for(registrar).patch(
        url,
        {"suggestion": {**suggestion, "district": "حي مصحح"}},
        format="json",
    )
    assert response.json()["suggestion"]["district"] == "حي مصحح"


def test_create_customer_marks_handled(registrar: User) -> None:
    body = create(registrar)
    response = client_for(registrar).post(
        f"{URL}{body['id']}/customer/",
        {"name": "عميل تجريبي", "mobile": "0550000000"},
        format="json",
    )
    assert response.status_code == 201
    assert response.json()["status"] == "handled"
    customer = Customer.objects.get(name="عميل تجريبي")
    assert response.json()["customer"]["code"] == customer.code
    assert response.json()["handled_by"]["id"] == registrar.pk
    again = client_for(registrar).post(
        f"{URL}{body['id']}/customer/", {"name": "x"}, format="json"
    )
    assert again.status_code == 409
    assert again.json()["code"] == "inbox_not_open"


def test_create_customer_needs_the_master_code(manager: User, executive: User) -> None:
    body = create(manager)
    response = client_for(executive).post(
        f"{URL}{body['id']}/customer/", {"name": "x"}, format="json"
    )
    assert response.status_code == 403


def test_dismiss_reopen_handle(registrar: User) -> None:
    body = create(registrar)
    url = f"{URL}{body['id']}/"
    api = client_for(registrar)
    assert api.post(f"{url}reopen/").status_code == 400
    assert api.post(f"{url}dismiss/").json()["status"] == "dismissed"
    assert api.patch(url, {"sender_name": "x"}, format="json").status_code == 409
    assert api.post(f"{url}extract/").status_code == 409
    assert api.post(f"{url}reopen/").json()["status"] == "new"
    assert api.post(f"{url}handled/").json()["status"] == "handled"
    actions = set(AuditEvent.objects.values_list("action", flat=True))
    assert {
        "lab.inbox.created",
        "lab.inbox.dismissed",
        "lab.inbox.reopened",
        "lab.inbox.handled",
    } <= actions
