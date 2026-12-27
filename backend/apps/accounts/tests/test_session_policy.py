"""P1-T02 acceptance tests: when a session ends, and password changes.

Spec: PROJECT_SUMMARY.md §3.4 and D-045. A session ends after 12 h without a
request, 72 h after sign-in whatever the activity, when the account is disabled,
or when its password version changes. A user with a temporary password can only
see who they are, sign out, or change the password.

POST /api/v1/auth/password/ {"current_password", "new_password"}
  -> 200 with the user (must_change_password now false). Other sessions end; this
     one stays signed in.
"""

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.accounts.services import set_password

from .conftest import GOOD, ME_URL, PASSWORD_URL, FakeClock, browser, login, post

pytestmark = pytest.mark.django_db

HOUR = 3600
PROTECTED_URL = "/api/v1/test-only/protected/"
NEW = "Granite-Slab-Window-3"
PLACEHOLDER = "Basalt-Column-River-9"


@pytest.fixture
def nora() -> User:
    return User.objects.create_user("nora", password=GOOD)


def signed_in(username: str = "nora", ip: str = "198.51.100.7") -> APIClient:
    client = browser(ip)
    assert login(client, username, GOOD).status_code == 200
    return client


def is_signed_in(client: APIClient) -> bool:
    status = client.get(ME_URL).status_code
    assert status in (200, 204)  # D-079: 204 when signed out
    return status == 200


# --- Idle and absolute limits ---------------------------------------------------


def test_session_ends_after_12_hours_idle(nora: User, clock: FakeClock) -> None:
    client = signed_in()
    clock.advance(12 * HOUR + 1)
    assert not is_signed_in(client)


def test_activity_keeps_the_session_alive(nora: User, clock: FakeClock) -> None:
    client = signed_in()
    for _ in range(4):
        clock.advance(11 * HOUR)
        assert is_signed_in(client)


def test_session_ends_72_hours_after_sign_in_even_when_active(
    nora: User, clock: FakeClock
) -> None:
    client = signed_in()
    for _ in range(6):  # 66 h of steady activity
        clock.advance(11 * HOUR)
        assert is_signed_in(client)
    clock.advance(6 * HOUR + 1)  # 72 h + 1 s after sign-in
    assert not is_signed_in(client)


def test_an_ended_session_stays_ended(nora: User, clock: FakeClock) -> None:
    client = signed_in()
    clock.advance(12 * HOUR + 1)
    assert not is_signed_in(client)
    clock.advance(-(12 * HOUR + 1))  # even if the clock went back
    assert not is_signed_in(client)


# --- Account changes end sessions -----------------------------------------------


def test_disabling_the_account_ends_its_sessions(nora: User) -> None:
    client = signed_in()
    nora.is_active = False
    nora.save(update_fields=["is_active"])
    assert not is_signed_in(client)


def test_password_set_elsewhere_ends_existing_sessions(nora: User) -> None:
    client = signed_in()
    set_password(nora, NEW, temporary=True)  # e.g. an admin's temporary password
    assert not is_signed_in(client)


# --- Temporary password must be changed first -----------------------------------


@pytest.fixture
def temp_user() -> User:
    user = User.objects.create_user("temp", password=PLACEHOLDER)
    set_password(user, GOOD, temporary=True)
    return user


@pytest.mark.urls("apps.accounts.tests.urls")
def test_temporary_password_blocks_everything_but_the_change(temp_user: User) -> None:
    client = signed_in("temp")
    me = client.get(ME_URL)
    assert me.status_code == 200
    assert me.json()["must_change_password"] is True

    blocked = client.get(PROTECTED_URL)
    assert blocked.status_code == 403
    assert blocked.json()["code"] == "password_change_required"

    changed = post(
        client, PASSWORD_URL, {"current_password": GOOD, "new_password": NEW}
    )
    assert changed.status_code == 200
    assert changed.json()["must_change_password"] is False
    assert client.get(PROTECTED_URL).status_code == 200


def test_temporary_password_user_can_still_sign_in_as_someone_else(
    temp_user: User, nora: User
) -> None:
    client = signed_in("temp")
    response = login(client, "nora", GOOD)
    assert response.status_code == 200
    assert client.get(ME_URL).json()["username"] == "nora"


@pytest.mark.urls("apps.accounts.tests.urls")
def test_ordinary_users_reach_protected_endpoints(nora: User) -> None:
    assert signed_in().get(PROTECTED_URL).status_code == 200


# --- Changing your own password (D-045) -----------------------------------------


def test_own_change_keeps_this_session_and_ends_the_others(nora: User) -> None:
    here = signed_in(ip="198.51.100.7")
    elsewhere = signed_in(ip="203.0.113.9")

    response = post(here, PASSWORD_URL, {"current_password": GOOD, "new_password": NEW})
    assert response.status_code == 200
    assert is_signed_in(here)
    assert not is_signed_in(elsewhere)

    nora.refresh_from_db()
    assert nora.check_password(NEW)


def test_change_requires_the_current_password(nora: User) -> None:
    client = signed_in()
    response = post(
        client, PASSWORD_URL, {"current_password": "not-it-123", "new_password": NEW}
    )
    assert response.status_code == 400
    assert response.json()["code"] == "invalid"
    codes = [e["code"] for e in response.json()["fields"]["current_password"]]
    assert codes == ["wrong_password"]
    nora.refresh_from_db()
    assert nora.check_password(GOOD)


def test_new_password_must_differ_from_the_current_one(nora: User) -> None:
    response = post(
        signed_in(), PASSWORD_URL, {"current_password": GOOD, "new_password": GOOD}
    )
    assert response.status_code == 400
    codes = [e["code"] for e in response.json()["fields"]["new_password"]]
    assert "password_unchanged" in codes


@pytest.mark.parametrize(
    ("new_password", "code"),
    [
        ("Ab-3xyz", "password_too_short"),
        ("8264019375", "password_entirely_numeric"),
        ("password123", "password_too_common"),
    ],
)
def test_new_password_follows_the_rules(
    nora: User, new_password: str, code: str
) -> None:
    response = post(
        signed_in(),
        PASSWORD_URL,
        {"current_password": GOOD, "new_password": new_password},
    )
    assert response.status_code == 400
    codes = [e["code"] for e in response.json()["fields"]["new_password"]]
    assert code in codes


def test_change_needs_a_session() -> None:
    response = post(
        browser(), PASSWORD_URL, {"current_password": GOOD, "new_password": NEW}
    )
    assert response.status_code == 403
    assert response.json()["code"] == "not_authenticated"
