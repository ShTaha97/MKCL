"""P1-T02 acceptance tests: sign-in, sign-out and "who am I" (written first, by Opus).

Spec: PROJECT_SUMMARY.md §3.4, D-008, D-044.

API (all under /api/v1/auth/):
- GET  csrf/      -> 204 and sets the `csrftoken` cookie (readable by JavaScript).
- POST login/     {"login": username-or-email, "password"} -> 200 with the user.
- POST logout/    -> 204, also when not signed in.
- GET  me/        -> 200 with the user, or 403 code "not_authenticated".
- POST password/  is covered in test_session_policy.py.

Error body (project-wide, every API error): {"code": str, "detail": str} plus, for
validation errors, "fields": {name: [{"code": str, "message": str}]}.
"""

from typing import Any

import pytest
from django.conf import settings
from django.contrib.auth.hashers import MD5PasswordHasher, identify_hasher

from apps.accounts.hashers import wrap_legacy_hash
from apps.accounts.models import User

from .conftest import (
    CSRF_URL,
    GOOD,
    LOGIN_URL,
    LOGOUT_URL,
    ME_URL,
    browser,
    login,
    post,
)
from .test_legacy_hashes import php_hash

pytestmark = pytest.mark.django_db

USER_KEYS = {
    "id",
    "username",
    "display_name",
    "email",
    "is_admin",
    "must_change_password",
    "permissions",
}


@pytest.fixture
def nora() -> User:
    return User.objects.create_user(
        "nora", email="nora@example.com", password=GOOD, display_name="نورة"
    )


# --- CSRF -----------------------------------------------------------------------


def test_csrf_endpoint_sets_a_cookie_the_frontend_can_read() -> None:
    client = browser()
    response = client.get(CSRF_URL)
    assert response.status_code == 204
    cookie = client.cookies["csrftoken"]
    assert cookie.value
    assert not cookie["httponly"]


def test_login_without_csrf_token_is_refused(nora: User) -> None:
    client = browser()
    response = client.post(
        LOGIN_URL, {"login": "nora", "password": GOOD}, format="json"
    )
    assert response.status_code == 403
    assert response.json()["code"] == "csrf_failed"
    assert client.get(ME_URL).status_code == 204


def test_logout_without_csrf_token_is_refused(nora: User) -> None:
    client = browser()
    assert login(client, "nora", GOOD).status_code == 200
    assert client.post(LOGOUT_URL).status_code == 403
    assert client.get(ME_URL).status_code == 200


# --- Sign-in --------------------------------------------------------------------


def test_login_by_username_returns_the_user_and_no_secrets(nora: User) -> None:
    response = login(browser(), "nora", GOOD)
    assert response.status_code == 200
    body = response.json()
    assert set(body) == USER_KEYS
    assert body == {
        "id": nora.pk,
        "username": "nora",
        "display_name": "نورة",
        "email": "nora@example.com",
        "is_admin": False,
        "must_change_password": False,
        "permissions": [],
    }


@pytest.mark.parametrize("identifier", ["NORA", " nora ", "Nora@Example.com"])
def test_login_accepts_username_or_email_in_any_case(
    nora: User, identifier: str
) -> None:
    assert login(browser(), identifier, GOOD).status_code == 200


def test_superuser_is_reported_as_admin() -> None:
    User.objects.create_superuser("boss", password=GOOD)
    assert login(browser(), "boss", GOOD).json()["is_admin"] is True


def test_login_records_last_sign_in(nora: User) -> None:
    login(browser(), "nora", GOOD)
    nora.refresh_from_db()
    assert nora.last_login is not None


def test_login_rotates_the_session_id(nora: User) -> None:
    client = browser()
    session = client.session
    session["before_login"] = True
    session.save()
    before = session.session_key

    assert login(client, "nora", GOOD).status_code == 200
    assert client.cookies[settings.SESSION_COOKIE_NAME].value != before


def test_session_cookie_is_httponly_and_lax(nora: User) -> None:
    client = browser()
    login(client, "nora", GOOD)
    cookie = client.cookies[settings.SESSION_COOKIE_NAME]
    assert cookie["httponly"]
    assert cookie["samesite"] == "Lax"


def test_legacy_php_password_signs_in_and_is_upgraded() -> None:
    user = User.objects.create_user("legacy")
    user.password = wrap_legacy_hash(php_hash("Old-Password-1"))
    user.save(update_fields=["password"])

    assert login(browser(), "legacy", "Old-Password-1").status_code == 200
    user.refresh_from_db()
    assert identify_hasher(user.password).algorithm != "bcrypt_php"


# --- One generic error, whatever went wrong (§3.4) ------------------------------


def failure_body(identifier: str, password: str, ip: str) -> tuple[int, Any]:
    response = login(browser(ip), identifier, password)
    return response.status_code, response.json()


def test_every_failed_login_gives_the_same_answer(nora: User) -> None:
    User.objects.create_user("disabled", password=GOOD, is_active=False)
    User.objects.create_user("nopassword")  # unusable password

    answers = [
        failure_body("nora", "wrong-password", "203.0.113.1"),
        failure_body("ghost", GOOD, "203.0.113.2"),
        failure_body("ghost@example.com", GOOD, "203.0.113.3"),
        failure_body("disabled", GOOD, "203.0.113.4"),
        failure_body("nopassword", GOOD, "203.0.113.5"),
    ]
    assert len({(status, str(body)) for status, body in answers}) == 1
    status, body = answers[0]
    assert status == 400
    assert body["code"] == "invalid_credentials"
    assert set(body) == {"code", "detail"}


def test_unknown_users_still_cost_a_password_hash(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Timing must not reveal whether a username exists."""
    calls: list[str] = []
    real_encode = MD5PasswordHasher.encode
    real_verify = MD5PasswordHasher.verify

    def encode(self: MD5PasswordHasher, password: str, salt: str) -> str:
        calls.append("encode")
        return real_encode(self, password, salt)

    def verify(self: MD5PasswordHasher, password: str, encoded: str) -> bool:
        calls.append("verify")
        return real_verify(self, password, encoded)

    monkeypatch.setattr(MD5PasswordHasher, "encode", encode)
    monkeypatch.setattr(MD5PasswordHasher, "verify", verify)

    for identifier in ("ghost", "ghost@example.com"):
        calls.clear()
        assert login(browser(), identifier, GOOD).status_code == 400
        assert calls, f"no password hashing for unknown user {identifier!r}"


@pytest.mark.parametrize(
    "payload",
    [{}, {"login": "nora"}, {"password": GOOD}, {"login": "", "password": ""}],
)
def test_incomplete_login_is_a_validation_error(
    nora: User, payload: dict[str, str]
) -> None:
    response = post(browser(), LOGIN_URL, payload)
    assert response.status_code == 400
    body = response.json()
    assert body["code"] == "invalid"
    assert set(body["fields"]) <= {"login", "password"}
    assert body["fields"]
    for errors in body["fields"].values():
        assert all({"code", "message"} == set(error) for error in errors)


# --- Who am I and sign-out ------------------------------------------------------


def test_me_answers_204_for_a_visitor() -> None:
    # D-079: a visitor is a normal state, not an error, so the console stays clean.
    response = browser().get(ME_URL)
    assert response.status_code == 204
    assert response.content == b""
    assert "no-store" in response["Cache-Control"]


def test_me_returns_the_signed_in_user(nora: User) -> None:
    client = browser()
    login(client, "nora", GOOD)
    response = client.get(ME_URL)
    assert response.status_code == 200
    assert response.json()["username"] == "nora"
    assert set(response.json()) == USER_KEYS


def test_me_is_never_cached(nora: User) -> None:
    client = browser()
    login(client, "nora", GOOD)
    assert "no-store" in client.get(ME_URL)["Cache-Control"]


def test_logout_ends_the_session(nora: User) -> None:
    client = browser()
    login(client, "nora", GOOD)
    assert post(client, LOGOUT_URL).status_code == 204
    assert client.get(ME_URL).status_code == 204


def test_logout_when_not_signed_in_is_harmless() -> None:
    assert post(browser(), LOGOUT_URL).status_code == 204
