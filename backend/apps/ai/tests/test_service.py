"""P5-T03: the Claude service. The SDK client is always a fake: no real API call.

`apps.ai.service`:
- no key -> AiNotConfigured (409 ai_not_configured), nothing is sent;
- Saudi IDs (10 digits starting with 1 or 2, Eastern digits too) are removed
  from the text sent and from every value returned;
- per-user hourly and global daily limits per feature -> AiRateLimited (429);
- every call writes one `ai.call` audit event with outcome and tokens, no content;
- SDK errors map to our codes; a refusal or a cut-off answer -> ai_no_answer;
- `read_deed` sends a PDF as a document block and an image as an image block,
  and never returns the owner's ID.
"""

import json
from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any

import anthropic
import httpx2
import pytest
from django.core.cache import cache
from django.core.files.base import ContentFile
from django.test import override_settings

from apps.accounts.models import User
from apps.ai import service
from apps.core import files, secrets
from apps.core.models import AuditEvent, FileKind

pytestmark = pytest.mark.django_db

MEMORY = {
    "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
KEY = "sk-ant-test-not-a-real-key"


class FakeMessages:
    def __init__(self, owner: "FakeClient") -> None:
        self.owner = owner

    def create(self, **kwargs: Any) -> Any:
        self.owner.calls.append(kwargs)
        if self.owner.error is not None:
            raise self.owner.error
        return self.owner.response


class FakeModels:
    def __init__(self, owner: "FakeClient") -> None:
        self.owner = owner

    def retrieve(self, model: str) -> Any:
        self.owner.calls.append({"retrieve": model})
        if self.owner.error is not None:
            raise self.owner.error
        return SimpleNamespace(id=model)


class FakeClient:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self.error: Exception | None = None
        self.response: Any = answer({})
        self.messages = FakeMessages(self)
        self.models = FakeModels(self)
        self.timeouts: list[float] = []


def answer(data: dict[str, Any], stop: str = "end_turn") -> Any:
    return SimpleNamespace(
        stop_reason=stop,
        content=[SimpleNamespace(type="text", text=json.dumps(data))],
        usage=SimpleNamespace(input_tokens=120, output_tokens=40),
    )


@pytest.fixture(autouse=True)
def _clear_cache() -> Iterator[None]:
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> FakeClient:
    client = FakeClient()

    def make(api_key: str, timeout: float) -> FakeClient:
        assert api_key == KEY
        client.timeouts.append(timeout)
        return client

    monkeypatch.setattr(service, "_client", make)
    return client


@pytest.fixture
def admin() -> User:
    return User.objects.create_superuser("root")


@pytest.fixture
def keyed(admin: User) -> User:
    secrets.set_secret(service.KEY_NAME, KEY, actor=admin)
    return admin


def request_error(cls: type[anthropic.APIStatusError], code: int) -> Exception:
    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    response = httpx2.Response(code, request=request)
    return cls("refused", response=response, body=None)


# Scrubbing ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("هوية 1012345678 للمالك", f"هوية {service.SCRUBBED} للمالك"),
        ("iqama 2123456789.", f"iqama {service.SCRUBBED}."),
        ("١٠١٢٣٤٥٦٧٨", service.SCRUBBED),
        ("جوال 0551234567", "جوال 0551234567"),
        ("3012345678 and 10123456789", "3012345678 and 10123456789"),
    ],
)
def test_scrub_ids(text: str, expected: str) -> None:
    assert service.scrub_ids(text) == expected


def test_scrub_value_walks_json() -> None:
    value = {"a": ["1012345678", 5], "b": {"c": "x 2012345678"}}
    assert service.scrub_value(value) == {
        "a": [service.SCRUBBED, 5],
        "b": {"c": f"x {service.SCRUBBED}"},
    }


# Settings ----------------------------------------------------------------------


def test_default_model_and_status(admin: User) -> None:
    status = service.current_status()
    assert status.model == "claude-sonnet-5-5"
    assert not status.configured


def test_update_settings_audits_the_model_never_the_key(admin: User) -> None:
    service.update_settings(admin, model="claude-sonnet-5-6", api_key=KEY)
    assert service.current_status() == service.Status(True, "claude-sonnet-5-6")
    event = AuditEvent.objects.get(action="ai.settings.updated")
    assert event.after == {"model": "claude-sonnet-5-6"}
    for row in AuditEvent.objects.all():
        assert KEY not in json.dumps([row.before, row.after, row.meta])
    service.update_settings(admin, model="claude-sonnet-5-6")
    assert AuditEvent.objects.filter(action="ai.settings.updated").count() == 1
    service.delete_key(admin)
    assert not service.current_status().configured


# Calls -------------------------------------------------------------------------


def test_without_a_key_nothing_is_sent(admin: User, fake: FakeClient) -> None:
    with pytest.raises(service.AiNotConfigured):
        service.extract_request("رسالة", admin)
    assert fake.calls == []


def test_unreadable_key_counts_as_none(
    keyed: User, fake: FakeClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(name: str) -> str:
        raise secrets.SecretUnreadable(name)

    monkeypatch.setattr(secrets, "get_secret", broken)
    with pytest.raises(service.AiNotConfigured):
        service.extract_request("رسالة", keyed)


def test_extract_request_sends_scrubbed_text_and_returns_fields(
    keyed: User, fake: FakeClient
) -> None:
    fake.response = answer(
        {
            "customer_name": "عميل تجريبي",
            "mobile": "0550000000",
            "city": "المدينة المنورة",
            "district": "حي تجريبي",
            "plan": "1234",
            "plot": "56",
            "service": "دراسة تربة",
            "notes": "هوية 1099999999",
            "extra": "ignored",
        }
    )
    result = service.extract_request(
        "عميل تجريبي هويته 1012345678 يريد دراسة تربة", keyed
    )
    assert result["customer_name"] == "عميل تجريبي"
    assert result["notes"] == f"هوية {service.SCRUBBED}"
    assert "extra" not in result
    call = fake.calls[0]
    assert call["model"] == "claude-sonnet-5-5"
    sent = call["messages"][0]["content"][0]["text"]
    assert "1012345678" not in sent
    assert service.SCRUBBED in sent
    schema = call["output_config"]["format"]["schema"]
    assert schema["additionalProperties"] is False
    assert set(schema["required"]) == set(service.INTAKE_FIELDS)
    assert fake.timeouts == [service.TIMEOUTS["intake"]]

    event = AuditEvent.objects.get(action="ai.call")
    assert event.meta["feature"] == "intake"
    assert event.meta["outcome"] == "ok"
    assert event.meta["input_tokens"] == 120
    assert "عميل" not in json.dumps(event.meta, ensure_ascii=False)


@pytest.mark.parametrize(
    "response",
    [
        answer({"a": 1}, stop="refusal"),
        answer({"a": 1}, stop="max_tokens"),
        SimpleNamespace(stop_reason="end_turn", content=[], usage=None),
        SimpleNamespace(
            stop_reason="end_turn",
            content=[SimpleNamespace(type="text", text="not json")],
            usage=None,
        ),
        SimpleNamespace(
            stop_reason="end_turn",
            content=[SimpleNamespace(type="text", text="[1]")],
            usage=None,
        ),
    ],
)
def test_unusable_answers(keyed: User, fake: FakeClient, response: Any) -> None:
    fake.response = response
    with pytest.raises(service.AiNoAnswer):
        service.extract_request("رسالة", keyed)
    assert AuditEvent.objects.get(action="ai.call").meta["outcome"] == "no_answer"


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (
            lambda: anthropic.APITimeoutError(
                request=httpx2.Request("POST", "https://x")
            ),
            service.AiTimeout,
        ),
        (
            lambda: request_error(anthropic.AuthenticationError, 401),
            service.AiKeyInvalid,
        ),
        (lambda: request_error(anthropic.NotFoundError, 404), service.AiModelUnknown),
        (lambda: request_error(anthropic.RateLimitError, 429), service.AiRateLimited),
        (
            lambda: request_error(anthropic.InternalServerError, 500),
            service.AiUnavailable,
        ),
    ],
)
def test_sdk_errors_are_translated(
    keyed: User, fake: FakeClient, error: Any, expected: type[Exception]
) -> None:
    fake.error = error()
    with pytest.raises(expected):
        service.extract_request("رسالة", keyed)
    event = AuditEvent.objects.get(action="ai.call")
    assert event.meta["outcome"] == getattr(expected, "default_code", None)


def test_limits_per_user_then_global(
    keyed: User, fake: FakeClient, settings: Any
) -> None:
    settings.MKCL_AI_LIMITS = {"intake": (2, 3)}
    other = User.objects.create_user("other")
    service.extract_request("1", keyed)
    service.extract_request("2", keyed)
    with pytest.raises(service.AiRateLimited):
        service.extract_request("3", keyed)
    service.extract_request("4", other)
    with pytest.raises(service.AiRateLimited):
        service.extract_request("5", other)
    assert len(fake.calls) == 3


def test_test_connection_uses_the_models_api(keyed: User, fake: FakeClient) -> None:
    assert service.test_connection(keyed) == "claude-sonnet-5-5"
    assert fake.calls == [{"retrieve": "claude-sonnet-5-5"}]
    fake.error = request_error(anthropic.AuthenticationError, 401)
    with pytest.raises(service.AiKeyInvalid):
        service.test_connection(keyed)
    outcomes = list(
        AuditEvent.objects.filter(action="ai.call")
        .order_by("pk")
        .values_list("meta__outcome", flat=True)
    )
    assert outcomes == ["ok", "ai_key_invalid"]


# Deeds -------------------------------------------------------------------------

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 100
PDF = b"%PDF-1.4\n" + b"0" * 100


@override_settings(STORAGES=MEMORY)
@pytest.mark.parametrize(
    ("data", "kind", "block"),
    [(PNG, FileKind.IMAGE, "image"), (PDF, FileKind.PDF, "document")],
)
def test_read_deed(
    keyed: User, fake: FakeClient, data: bytes, kind: str, block: str
) -> None:
    stored = files.store_bytes(data, name="deed", kind=kind, user=keyed)
    fake.response = answer(
        {
            "deed_number": "312345678901",
            "deed_date": "1445/01/01",
            "owner": "مالك تجريبي 1012345678",
            "city": "المدينة",
            "district": "حي",
            "plan": "1",
            "plot": "2",
            "block": "",
            "area": "450",
            "notes": "",
            "owner_id": "1012345678",
        }
    )
    result = service.read_deed(stored, keyed)
    assert result["deed_number"] == "312345678901"
    assert result["owner"] == f"مالك تجريبي {service.SCRUBBED}"
    assert "owner_id" not in result
    assert "1012345678" not in json.dumps(result)
    sent = fake.calls[0]["messages"][0]["content"]
    assert sent[0]["type"] == block
    assert sent[0]["source"]["type"] == "base64"
    assert fake.timeouts == [service.TIMEOUTS["deed"]]
    assert AuditEvent.objects.get(action="ai.call").meta["feature"] == "deed"


@override_settings(STORAGES=MEMORY)
def test_read_deed_refuses_other_files(keyed: User, fake: FakeClient) -> None:
    sheet = files.store_bytes(b"PK\x03\x04rest", name="a.xlsx", kind="xlsx")
    with pytest.raises(service.AiBadFile):
        service.read_deed(sheet, keyed)
    big = files.save_file(
        ContentFile(PNG),
        name="big.png",
        size=service.DEED_MAX_BYTES + 1,
        sha256="0" * 64,
        content_type="image/png",
        kind=FileKind.IMAGE,
        user=keyed,
    )
    with pytest.raises(service.AiBadFile):
        service.read_deed(big, keyed)
    assert fake.calls == []


def test_the_real_client_has_timeouts() -> None:
    client = service._client(KEY, 12.0)
    assert client.max_retries == 1
    timeout = client.timeout
    assert isinstance(timeout, anthropic.Timeout)
    assert timeout.read == 12.0
    assert timeout.connect == service.CONNECT_TIMEOUT
