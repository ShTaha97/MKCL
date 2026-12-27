"""P1-T04: the encrypted secrets store (D-053).

`apps.core.secrets`:
- `SECRET_NAMES`: the allowed names (for now {"anthropic_api_key"}); any other
  name raises ValueError.
- `set_secret(name, value, *, actor, request=None)`, `delete_secret(name, *,
  actor, request=None)`: each writes an audit event ("secrets.set" /
  "secrets.deleted", meta {"name": name}), never the value.
- `get_secret(name) -> str | None`, `has_secret(name) -> bool`.
- `rotate_secrets() -> int`: re-encrypts every secret with the first key and
  returns how many it rewrote (also `manage.py rotate_secrets`).
- Keys: `settings.MKCL_SECRETS_KEY`, a list of Fernet keys (env: comma-separated).
  The first encrypts; all decrypt. No key -> ImproperlyConfigured when used. A
  stored secret no key can open -> `SecretUnreadable` on get.
"""

from typing import Any

import pytest
from cryptography.fernet import Fernet
from django.core.exceptions import ImproperlyConfigured
from django.core.management import call_command

from apps.accounts.models import User
from apps.core.models import AuditEvent, Secret
from apps.core.secrets import (
    SecretUnreadable,
    delete_secret,
    get_secret,
    has_secret,
    rotate_secrets,
    set_secret,
)

pytestmark = pytest.mark.django_db

NAME = "anthropic_api_key"
VALUE = "sk-ant-test-0123456789"


def new_key() -> str:
    return Fernet.generate_key().decode()


@pytest.fixture
def admin() -> User:
    return User.objects.create_superuser("root")


@pytest.fixture
def one_key(settings: Any) -> str:
    key = new_key()
    settings.MKCL_SECRETS_KEY = [key]
    return key


def test_round_trip(admin: User, one_key: str) -> None:
    assert get_secret(NAME) is None
    assert not has_secret(NAME)
    set_secret(NAME, VALUE, actor=admin)
    assert get_secret(NAME) == VALUE
    assert has_secret(NAME)


def test_stored_value_is_encrypted(admin: User, one_key: str) -> None:
    set_secret(NAME, VALUE, actor=admin)
    row = Secret.objects.get(name=NAME)
    stored = str(row.ciphertext)
    assert VALUE not in stored
    assert Fernet(one_key.encode()).decrypt(stored.encode()).decode() == VALUE


def test_setting_again_replaces_the_value(admin: User, one_key: str) -> None:
    set_secret(NAME, VALUE, actor=admin)
    set_secret(NAME, "sk-ant-other", actor=admin)
    assert get_secret(NAME) == "sk-ant-other"
    assert Secret.objects.count() == 1


def test_delete(admin: User, one_key: str) -> None:
    set_secret(NAME, VALUE, actor=admin)
    delete_secret(NAME, actor=admin)
    assert get_secret(NAME) is None


def test_unknown_names_are_refused(admin: User, one_key: str) -> None:
    with pytest.raises(ValueError):
        set_secret("aws_key", VALUE, actor=admin)
    with pytest.raises(ValueError):
        get_secret("aws_key")


def test_changes_are_audited_without_the_value(admin: User, one_key: str) -> None:
    set_secret(NAME, VALUE, actor=admin)
    delete_secret(NAME, actor=admin)
    events = list(AuditEvent.objects.order_by("id"))
    assert [e.action for e in events] == ["secrets.set", "secrets.deleted"]
    for event in events:
        assert event.meta == {"name": NAME}
        assert event.actor_id == admin.pk
        flat = f"{event.before}{event.after}{event.meta}"
        assert VALUE not in flat


def test_no_key_configured_is_an_error(admin: User, settings: Any) -> None:
    settings.MKCL_SECRETS_KEY = []
    with pytest.raises(ImproperlyConfigured):
        set_secret(NAME, VALUE, actor=admin)


def test_key_rotation(admin: User, settings: Any) -> None:
    old, new = new_key(), new_key()
    settings.MKCL_SECRETS_KEY = [old]
    set_secret(NAME, VALUE, actor=admin)

    settings.MKCL_SECRETS_KEY = [new, old]  # new key first, old still listed
    assert get_secret(NAME) == VALUE
    assert rotate_secrets() == 1

    settings.MKCL_SECRETS_KEY = [new]  # old key retired
    assert get_secret(NAME) == VALUE


def test_rotate_command(admin: User, settings: Any) -> None:
    old, new = new_key(), new_key()
    settings.MKCL_SECRETS_KEY = [old]
    set_secret(NAME, VALUE, actor=admin)
    settings.MKCL_SECRETS_KEY = [new, old]
    call_command("rotate_secrets")
    settings.MKCL_SECRETS_KEY = [new]
    assert get_secret(NAME) == VALUE


def test_a_secret_no_key_opens_is_reported(admin: User, settings: Any) -> None:
    settings.MKCL_SECRETS_KEY = [new_key()]
    set_secret(NAME, VALUE, actor=admin)
    settings.MKCL_SECRETS_KEY = [new_key()]
    with pytest.raises(SecretUnreadable):
        get_secret(NAME)


def test_production_settings_require_the_key() -> None:
    """config/settings/prod.py refuses to start without MKCL_SECRETS_KEY."""
    from pathlib import Path

    prod = (Path(__file__).parents[3] / "config/settings/prod.py").read_text()
    assert "MKCL_SECRETS_KEY" in prod
