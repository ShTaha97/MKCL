"""P5-T03: the AI settings API. The key is write-only; settings need
`admin.settings.manage`; status is open to anyone signed in."""

import json
from typing import Any

import pytest
from django.core.cache import cache

from apps.access.tests.conftest import client_for, grant
from apps.accounts.models import User
from apps.ai import service
from apps.core.models import AuditEvent

from .test_service import KEY, FakeClient

pytestmark = pytest.mark.django_db

URL = "/api/v1/ai/"


@pytest.fixture
def admin() -> User:
    user = User.objects.create_user("sysadmin")
    grant(user, "administrator")
    return user


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> FakeClient:
    cache.clear()
    client = FakeClient()
    monkeypatch.setattr(service, "_client", lambda api_key, timeout: client)
    return client


def test_status_for_anyone_signed_in() -> None:
    user = User.objects.create_user("plain")
    assert client_for(user).get(f"{URL}status/").json() == {"configured": False}


def test_settings_need_the_admin_code() -> None:
    user = User.objects.create_user("plain")
    grant(user, "lab_manager")
    api = client_for(user)
    assert api.get(f"{URL}settings/").status_code == 403
    assert (
        api.patch(f"{URL}settings/", {"model": "x-y"}, format="json").status_code == 403
    )
    assert api.delete(f"{URL}settings/key/").status_code == 403
    assert api.post(f"{URL}settings/test/").status_code == 403


def test_set_key_and_model_never_returns_the_key(admin: User) -> None:
    api = client_for(admin)
    body = api.get(f"{URL}settings/").json()
    assert body["has_key"] is False
    assert body["model"] == body["default_model"] == "claude-sonnet-5-5"

    response = api.patch(
        f"{URL}settings/",
        {"api_key": KEY, "model": "claude-sonnet-5-6"},
        format="json",
    )
    assert response.status_code == 200
    assert response.json()["has_key"] is True
    assert response.json()["model"] == "claude-sonnet-5-6"
    assert KEY not in response.content.decode()
    assert KEY not in api.get(f"{URL}settings/").content.decode()
    for row in AuditEvent.objects.all():
        assert KEY not in json.dumps([row.before, row.after, row.meta])

    assert api.delete(f"{URL}settings/key/").status_code == 204
    assert api.get(f"{URL}settings/").json()["has_key"] is False


@pytest.mark.parametrize(
    "body",
    [{"model": "Bad Model!"}, {"api_key": "short"}],
)
def test_invalid_settings(admin: User, body: dict[str, Any]) -> None:
    response = client_for(admin).patch(f"{URL}settings/", body, format="json")
    assert response.status_code == 400


def test_test_connection(admin: User, fake: FakeClient) -> None:
    api = client_for(admin)
    response = api.post(f"{URL}settings/test/")
    assert response.status_code == 409
    assert response.json()["code"] == "ai_not_configured"
    api.patch(f"{URL}settings/", {"api_key": KEY}, format="json")
    response = api.post(f"{URL}settings/test/")
    assert response.status_code == 200
    assert response.json() == {"model": "claude-sonnet-5-5"}
