"""P1-T02 acceptance tests: login throttling (PROJECT_SUMMARY.md §3.4).

| Counter                      | Limit        | Wait   | settings key |
| username + IP                | 5 failures   | 5 min  | "user_ip"    |
| one account, any IP          | 20 failures  | 15 min | "account"    |
| one IP, across accounts      | 30 failures  | 15 min | "ip"         |
| whole system                 | 500 failures | 5 min  | "global"     |

`settings.MKCL_LOGIN_THROTTLES` maps each key to (limit, wait_seconds). Reaching
a limit locks that counter for its wait, counted from the failure that reached
it. While locked, every attempt (even with the right password) gets HTTP 429,
body code "throttled", and a `Retry-After` header with the whole seconds left.
Attempts refused with 429 do not count and do not extend the lock. A successful
sign-in clears the username + IP counter. The account counter follows the
account, whether the user typed the username or the e-mail.
"""

from typing import Any

import pytest

from apps.accounts.models import User

from .conftest import GOOD, PASSWORD_URL, FakeClock, browser, login, post

pytestmark = pytest.mark.django_db

WRONG = "not-the-password"
NEW = "Granite-Slab-Window-3"


@pytest.fixture
def nora() -> User:
    return User.objects.create_user("nora", email="nora@example.com", password=GOOD)


def attempt(identifier: str, password: str, ip: str = "198.51.100.7") -> Any:
    return login(browser(ip), identifier, password)


def assert_throttled(response: Any, retry_after: int) -> None:
    assert response.status_code == 429
    assert response.json()["code"] == "throttled"
    assert int(response["Retry-After"]) == retry_after


def test_settings_carry_the_spec_limits(settings: Any) -> None:
    assert settings.MKCL_LOGIN_THROTTLES == {
        "user_ip": (5, 300),
        "account": (20, 900),
        "ip": (30, 900),
        "global": (500, 300),
    }


def test_five_failures_from_one_ip_lock_that_username_for_5_minutes(
    nora: User, clock: FakeClock
) -> None:
    for _ in range(5):
        assert attempt("nora", WRONG).status_code == 400
    assert_throttled(attempt("nora", GOOD), 300)

    clock.advance(200)
    assert_throttled(attempt("nora", GOOD), 100)  # refused attempts do not extend

    clock.advance(100)
    assert attempt("nora", GOOD).status_code == 200


def test_the_lock_is_per_ip(nora: User) -> None:
    for _ in range(5):
        attempt("nora", WRONG, ip="198.51.100.7")
    assert attempt("nora", GOOD, ip="203.0.113.50").status_code == 200


def test_success_clears_the_username_ip_counter(nora: User) -> None:
    for _ in range(4):
        attempt("nora", WRONG)
    assert attempt("nora", GOOD).status_code == 200
    for _ in range(4):
        assert attempt("nora", WRONG).status_code == 400
    assert attempt("nora", GOOD).status_code == 200


def test_twenty_failures_from_many_ips_lock_the_account(
    nora: User, clock: FakeClock
) -> None:
    for n in range(20):
        identifier = "nora" if n % 2 else "Nora@Example.com"
        assert attempt(identifier, WRONG, ip=f"10.0.0.{n + 1}").status_code == 400
    assert_throttled(attempt("nora", GOOD, ip="10.0.1.1"), 900)
    clock.advance(900)
    assert attempt("nora", GOOD, ip="10.0.1.1").status_code == 200


def test_thirty_failures_from_one_ip_lock_that_ip(nora: User, clock: FakeClock) -> None:
    for n in range(30):
        assert attempt(f"ghost{n}", WRONG, ip="192.0.2.66").status_code == 400
    assert_throttled(attempt("nora", GOOD, ip="192.0.2.66"), 900)
    assert attempt("nora", GOOD, ip="192.0.2.67").status_code == 200
    clock.advance(900)
    assert attempt("nora", GOOD, ip="192.0.2.66").status_code == 200


def test_system_wide_limit(nora: User, clock: FakeClock, settings: Any) -> None:
    settings.MKCL_LOGIN_THROTTLES = {
        **settings.MKCL_LOGIN_THROTTLES,
        "global": (3, 300),
    }
    for n in range(3):
        assert attempt(f"ghost{n}", WRONG, ip=f"10.9.0.{n + 1}").status_code == 400
    assert_throttled(attempt("nora", GOOD, ip="10.9.1.1"), 300)
    clock.advance(300)
    assert attempt("nora", GOOD, ip="10.9.1.1").status_code == 200


def test_unknown_usernames_are_throttled_like_real_ones(clock: FakeClock) -> None:
    for _ in range(5):
        assert attempt("ghost", WRONG).status_code == 400
    assert_throttled(attempt("ghost", WRONG), 300)


def test_wrong_current_password_on_change_is_throttled_too(
    nora: User, clock: FakeClock
) -> None:
    """A hijacked session must not allow unlimited guesses at the password."""
    client = browser()
    assert login(client, "nora", GOOD).status_code == 200
    for _ in range(5):
        response = post(
            client, PASSWORD_URL, {"current_password": WRONG, "new_password": NEW}
        )
        assert response.status_code == 400
    locked = post(client, PASSWORD_URL, {"current_password": GOOD, "new_password": NEW})
    assert_throttled(locked, 300)
    nora.refresh_from_db()
    assert nora.check_password(GOOD)

    clock.advance(300)
    done = post(client, PASSWORD_URL, {"current_password": GOOD, "new_password": NEW})
    assert done.status_code == 200
