"""P1-T08: in-app notifications (spec §4.4; D-063..D-065). Written first, by Opus.

New app `apps.notifications`:
- `kinds.KINDS: dict[str, frozenset[str]]`: each message code and the exact set
  of parameter names it takes. It starts with "system.notice" ({"text"}); later
  modules add theirs. The frontend holds the ar/en text for each kind.
- `services.notify(recipients, kind, *, params=None, target=None, actor=None)`:
  - unknown kind, params whose names differ from the kind's, or values that
    cannot be stored as JSON -> ValueError (raised at once, not later);
  - the rows are created only when the surrounding transaction commits
    (`transaction.on_commit`); a rollback sends nothing;
  - each recipient once; inactive users and the actor are skipped;
  - `target` is a model instance, stored as target_type ("app.model") and
    target_id (str pk);
  - afterwards each recipient keeps only their newest
    settings.MKCL_NOTIFICATIONS_KEEP (100) notifications.
- `models.Notification`: recipient, kind, params, target_type, target_id,
  created_at, read_at (null = unread).

API under /api/v1/notifications/ (signed-in users; only their own):
- GET  ""               newest first, a plain array of
                        {id, kind, params, target_type, target_id, created_at, read}
- GET  "unread-count/"  {"unread": n}
- POST "read-all/"      204; marks every one read (opening the screen), or with
                        {"up_to": id} only those with id <= up_to (the ones the
                        screen showed). A GET never changes anything.
"""

from collections.abc import Callable
from contextlib import AbstractContextManager
from typing import Any

import pytest
from django.db import transaction
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.notifications.kinds import KINDS
from apps.notifications.models import Notification
from apps.notifications.services import notify

pytestmark = pytest.mark.django_db

URL = "/api/v1/notifications/"
Capture = Callable[..., AbstractContextManager[list[Callable[[], Any]]]]


@pytest.fixture
def nora() -> User:
    return User.objects.create_user("nora")


@pytest.fixture
def omar() -> User:
    return User.objects.create_user("omar")


def send(capture: Capture, *args: Any, **kwargs: Any) -> None:
    with capture(execute=True):
        notify(*args, **kwargs)


def client_for(user: User) -> APIClient:
    client = APIClient()
    client.force_login(user)
    return client


# --- The service ----------------------------------------------------------------


def test_the_generic_kind_exists() -> None:
    assert KINDS["system.notice"] == frozenset({"text"})


def test_notify_creates_one_row_per_recipient(
    nora: User, omar: User, django_capture_on_commit_callbacks: Capture
) -> None:
    target = User.objects.create_user("target")
    send(
        django_capture_on_commit_callbacks,
        [nora, omar, nora],
        "system.notice",
        params={"text": "hello"},
        target=target,
    )
    rows = Notification.objects.order_by("recipient__username")
    assert [r.recipient for r in rows] == [nora, omar]
    for row in rows:
        assert row.kind == "system.notice"
        assert row.params == {"text": "hello"}
        assert row.target_type == "accounts.user"
        assert row.target_id == str(target.pk)
        assert row.read_at is None


def test_nothing_is_sent_before_the_commit(
    nora: User, django_capture_on_commit_callbacks: Capture
) -> None:
    with django_capture_on_commit_callbacks(execute=False) as callbacks:
        notify([nora], "system.notice", params={"text": "x"})
        assert not Notification.objects.exists()
    assert callbacks


def test_a_rollback_sends_nothing(
    nora: User, django_capture_on_commit_callbacks: Capture
) -> None:
    class Boom(Exception):
        pass

    with (
        django_capture_on_commit_callbacks(execute=True),
        pytest.raises(Boom),
        transaction.atomic(),
    ):
        notify([nora], "system.notice", params={"text": "x"})
        raise Boom
    assert not Notification.objects.exists()


def test_the_actor_and_inactive_users_are_skipped(
    nora: User, omar: User, django_capture_on_commit_callbacks: Capture
) -> None:
    gone = User.objects.create_user("gone", is_active=False)
    send(
        django_capture_on_commit_callbacks,
        [nora, omar, gone],
        "system.notice",
        params={"text": "x"},
        actor=nora,
    )
    assert [n.recipient for n in Notification.objects.all()] == [omar]


@pytest.mark.parametrize(
    ("kind", "params"),
    [
        ("no.such.kind", {}),
        ("system.notice", {}),
        ("system.notice", {"text": "x", "extra": "y"}),
        ("system.notice", None),
    ],
)
def test_bad_kinds_and_params_fail_at_once(
    nora: User, kind: str, params: dict[str, Any] | None
) -> None:
    with pytest.raises(ValueError):
        notify([nora], kind, params=params)


def test_each_user_keeps_only_the_newest(
    nora: User,
    omar: User,
    settings: Any,
    django_capture_on_commit_callbacks: Capture,
) -> None:
    settings.MKCL_NOTIFICATIONS_KEEP = 3
    for n in range(5):
        send(
            django_capture_on_commit_callbacks,
            [nora],
            "system.notice",
            params={"text": str(n)},
        )
    send(
        django_capture_on_commit_callbacks,
        [omar],
        "system.notice",
        params={"text": "o"},
    )
    kept = [
        n.params["text"]
        for n in Notification.objects.filter(recipient=nora).order_by("id")
    ]
    assert kept == ["2", "3", "4"]
    assert Notification.objects.filter(recipient=omar).count() == 1


def test_the_default_is_100() -> None:
    from django.conf import settings

    assert settings.MKCL_NOTIFICATIONS_KEEP == 100


# --- The API --------------------------------------------------------------------


def make(user: User, text: str) -> Notification:
    return Notification.objects.create(
        recipient=user, kind="system.notice", params={"text": text}
    )


def test_list_is_newest_first_and_only_mine(nora: User, omar: User) -> None:
    make(nora, "first")
    make(nora, "second")
    make(omar, "not mine")
    body = client_for(nora).get(URL).json()
    assert [n["params"]["text"] for n in body] == ["second", "first"]
    assert set(body[0]) == {
        "id",
        "kind",
        "params",
        "target_type",
        "target_id",
        "created_at",
        "read",
    }
    assert body[0]["read"] is False


def test_unread_count(nora: User, omar: User) -> None:
    make(nora, "a")
    make(nora, "b")
    make(omar, "c")
    assert client_for(nora).get(f"{URL}unread-count/").json() == {"unread": 2}


def test_reading_the_list_changes_nothing(nora: User) -> None:
    make(nora, "a")
    client = client_for(nora)
    client.get(URL)
    assert client.get(f"{URL}unread-count/").json() == {"unread": 1}


def test_read_all_marks_only_mine(nora: User, omar: User) -> None:
    make(nora, "a")
    make(omar, "b")
    client = client_for(nora)
    assert client.post(f"{URL}read-all/").status_code == 204
    assert client.get(f"{URL}unread-count/").json() == {"unread": 0}
    assert all(n["read"] for n in client.get(URL).json())
    assert client_for(omar).get(f"{URL}unread-count/").json() == {"unread": 1}


def test_read_all_keeps_the_first_read_time(nora: User) -> None:
    note = make(nora, "a")
    client = client_for(nora)
    client.post(f"{URL}read-all/")
    note.refresh_from_db()
    first = note.read_at
    client.post(f"{URL}read-all/")
    note.refresh_from_db()
    assert note.read_at == first


@pytest.mark.parametrize("path", ["", "unread-count/"])
def test_needs_a_session(path: str) -> None:
    response = APIClient().get(URL + path)
    assert response.status_code == 403
    assert response.json()["code"] == "not_authenticated"


# --- Review additions -----------------------------------------------------------


def test_params_that_cannot_be_stored_fail_at_once(nora: User) -> None:
    with pytest.raises(ValueError):
        notify([nora], "system.notice", params={"text": object()})


def test_read_all_up_to_leaves_newer_ones_unread(nora: User) -> None:
    """The screen marks what it showed; one that arrived since stays unread."""
    shown = make(nora, "shown")
    make(nora, "arrived later")
    client = client_for(nora)
    response = client.post(f"{URL}read-all/", {"up_to": shown.pk}, format="json")
    assert response.status_code == 204
    assert client.get(f"{URL}unread-count/").json() == {"unread": 1}


def test_read_all_up_to_must_be_a_number(nora: User) -> None:
    response = client_for(nora).post(f"{URL}read-all/", {"up_to": "x"}, format="json")
    assert response.status_code == 400
    assert response.json()["code"] == "invalid"
