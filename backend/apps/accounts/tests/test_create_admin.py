"""P1-T01 acceptance tests: the first administrator comes from the command line.

D-038: there is no web setup page. `pnpm admin:create` runs
`python manage.py create_admin` inside the backend container.
Interactive: asks for the password twice with getpass.
Non-interactive (`--no-input`): reads it from MKCL_ADMIN_PASSWORD.
"""

import getpass
from io import StringIO

import pytest
from django.core.management import CommandError, call_command

from apps.accounts.models import User

pytestmark = pytest.mark.django_db

GOOD = "Sand-Dune-Tower-7"


def run(*args: str) -> str:
    out = StringIO()
    call_command("create_admin", *args, stdout=out)
    return out.getvalue()


def test_no_input_creates_an_active_superuser(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MKCL_ADMIN_PASSWORD", GOOD)
    output = run(
        "--no-input",
        "--username=Boss",
        "--email=Boss@Example.com",
        "--display-name=المدير العام",
    )
    user = User.objects.get(username="boss")
    assert user.is_superuser and user.is_staff and user.is_active
    assert user.must_change_password is False
    assert user.email == "boss@example.com"
    assert user.display_name == "المدير العام"
    assert user.check_password(GOOD)
    assert "boss" in output
    assert GOOD not in output


def test_interactive_asks_for_the_password_twice(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    answers = iter([GOOD, GOOD])
    monkeypatch.setattr(getpass, "getpass", lambda prompt="": next(answers))
    run("--username=boss", "--display-name=Admin")
    assert User.objects.get(username="boss").check_password(GOOD)


def test_interactive_refuses_when_the_two_passwords_differ(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    answers = iter([GOOD, GOOD + "x"])
    monkeypatch.setattr(getpass, "getpass", lambda prompt="": next(answers))
    with pytest.raises(CommandError):
        run("--username=boss", "--display-name=Admin")
    assert not User.objects.exists()


def test_no_input_without_the_environment_variable_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("MKCL_ADMIN_PASSWORD", raising=False)
    with pytest.raises(CommandError):
        run("--no-input", "--username=boss", "--display-name=Admin")
    assert not User.objects.exists()


def test_weak_password_is_refused_with_the_reason(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MKCL_ADMIN_PASSWORD", "12345678")
    with pytest.raises(CommandError):
        run("--no-input", "--username=boss", "--display-name=Admin")
    assert not User.objects.exists()


@pytest.mark.parametrize("username", ["1boss", "b", "boss@example.com"])
def test_invalid_username_is_refused(
    monkeypatch: pytest.MonkeyPatch, username: str
) -> None:
    monkeypatch.setenv("MKCL_ADMIN_PASSWORD", GOOD)
    with pytest.raises(CommandError):
        run("--no-input", f"--username={username}", "--display-name=Admin")
    assert not User.objects.exists()


def test_existing_username_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    User.objects.create_user("boss")
    monkeypatch.setenv("MKCL_ADMIN_PASSWORD", GOOD)
    with pytest.raises(CommandError):
        run("--no-input", "--username=BOSS", "--display-name=Admin")
    assert User.objects.count() == 1
