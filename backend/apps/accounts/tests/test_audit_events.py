"""P1-T04: the sign-in code writes the security trail (D-054).

Event shapes:
- auth.login.succeeded  actor=user, target=user, meta {"login": typed text}
- auth.login.failed     no actor, target=the user when the name matched one,
                        meta {"login": typed text}
- auth.login.throttled  no actor, meta {"login": typed text, "retry_after": int}
- auth.logout           actor=user (nothing when nobody was signed in)
- auth.password.changed actor=user, target=user (own change, D-045)
- auth.password.temporary_set  actor=whoever set it, target=user
- accounts.superuser.created   no actor, target=user, meta {"via": "command"}
Every event carries the client IP. No event ever contains a password.
"""

from typing import Any

import pytest
from django.core.management import call_command

from apps.accounts.models import User
from apps.accounts.services import set_password
from apps.core.models import AuditEvent

from .conftest import GOOD, LOGOUT_URL, PASSWORD_URL, browser, login, post

pytestmark = pytest.mark.django_db

IP = "198.51.100.7"
NEW = "Granite-Slab-Window-3"
WRONG = "not-the-password"


@pytest.fixture
def nora() -> User:
    return User.objects.create_user("nora", password=GOOD)


def only(action: str) -> AuditEvent:
    events = list(AuditEvent.objects.filter(action=action))
    assert len(events) == 1, [e.action for e in AuditEvent.objects.all()]
    return events[0]


def no_password_in(event: AuditEvent, *passwords: str) -> None:
    flat = str({k: v for k, v in vars(event).items() if not k.startswith("_")})
    for password in passwords:
        assert password not in flat


def test_successful_sign_in(nora: User) -> None:
    login(browser(IP), "NORA", GOOD)
    event = only("auth.login.succeeded")
    assert event.actor_id == nora.pk
    assert event.target_id == str(nora.pk)
    assert event.meta == {"login": "NORA"}
    assert event.ip == IP
    no_password_in(event, GOOD)


def test_failed_sign_in_with_a_known_and_an_unknown_name(nora: User) -> None:
    login(browser(IP), "nora", WRONG)
    login(browser(IP), "ghost", WRONG)
    known, unknown = AuditEvent.objects.filter(action="auth.login.failed").order_by(
        "id"
    )
    assert known.actor_id is None
    assert known.target_id == str(nora.pk)
    assert known.meta == {"login": "nora"}
    assert unknown.target_id == ""
    assert unknown.meta == {"login": "ghost"}
    for event in (known, unknown):
        assert event.ip == IP
        no_password_in(event, WRONG)


def test_lockout(nora: User) -> None:
    for _ in range(5):
        login(browser(IP), "nora", WRONG)
    login(browser(IP), "nora", GOOD)
    event = only("auth.login.throttled")
    assert event.meta == {"login": "nora", "retry_after": 300}
    no_password_in(event, GOOD, WRONG)


def test_sign_out(nora: User) -> None:
    client = browser(IP)
    login(client, "nora", GOOD)
    post(client, LOGOUT_URL)
    assert only("auth.logout").actor_id == nora.pk


def test_sign_out_when_not_signed_in_records_nothing() -> None:
    post(browser(IP), LOGOUT_URL)
    assert not AuditEvent.objects.filter(action="auth.logout").exists()


def test_own_password_change(nora: User) -> None:
    client = browser(IP)
    login(client, "nora", GOOD)
    post(client, PASSWORD_URL, {"current_password": GOOD, "new_password": NEW})
    event = only("auth.password.changed")
    assert event.actor_id == nora.pk
    assert event.target_id == str(nora.pk)
    no_password_in(event, GOOD, NEW)


def test_temporary_password_set_by_someone_else(nora: User) -> None:
    admin = User.objects.create_superuser("root")
    set_password(nora, NEW, temporary=True, actor=admin)
    event = only("auth.password.temporary_set")
    assert event.actor_id == admin.pk
    assert event.target_id == str(nora.pk)
    no_password_in(event, NEW)


def test_create_admin_command(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MKCL_ADMIN_PASSWORD", GOOD)
    call_command("create_admin", "--no-input", "--username=boss", "--display-name=B")
    event = only("accounts.superuser.created")
    assert event.target_id == str(User.objects.get(username="boss").pk)
    assert event.meta == {"via": "command"}
    no_password_in(event, GOOD)


def test_a_failed_change_of_password_records_no_change(nora: User) -> None:
    client = browser(IP)
    login(client, "nora", GOOD)
    response: Any = post(
        client, PASSWORD_URL, {"current_password": WRONG, "new_password": NEW}
    )
    assert response.status_code == 400
    assert not AuditEvent.objects.filter(action="auth.password.changed").exists()


def test_a_lockout_is_recorded_once_not_for_every_refused_attempt(
    nora: User,
) -> None:
    """Refused attempts while locked add nothing, so the log cannot be flooded."""
    for _ in range(5):
        login(browser(IP), "nora", WRONG)
    for _ in range(10):
        assert login(browser(IP), "nora", GOOD).status_code == 429
    assert AuditEvent.objects.filter(action="auth.login.throttled").count() == 1
    assert AuditEvent.objects.filter(action="auth.login.failed").count() == 5


def test_wrong_current_password_guesses_and_their_lockout_are_recorded(
    nora: User,
) -> None:
    client = browser(IP)
    login(client, "nora", GOOD)
    for _ in range(5):
        post(client, PASSWORD_URL, {"current_password": WRONG, "new_password": NEW})
    for _ in range(3):  # refused while locked: not recorded
        post(client, PASSWORD_URL, {"current_password": GOOD, "new_password": NEW})

    failed = AuditEvent.objects.filter(action="auth.password.change_failed")
    assert failed.count() == 5
    assert {e.actor_id for e in failed} == {nora.pk}
    lockout = only("auth.login.throttled")
    assert lockout.actor_id == nora.pk
    assert lockout.meta == {
        "login": "nora",
        "retry_after": 300,
        "via": "password_change",
    }
    for event in (*failed, lockout):
        no_password_in(event, GOOD, WRONG, NEW)
