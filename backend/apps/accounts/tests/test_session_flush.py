"""A session that was refused for a disabled account never comes back."""

import pytest

from apps.accounts.models import User

from .conftest import GOOD, ME_URL, browser, login

pytestmark = pytest.mark.django_db


def test_enabling_the_account_again_does_not_revive_the_session() -> None:
    user = User.objects.create_user("nora", password=GOOD)
    client = browser()
    assert login(client, "nora", GOOD).status_code == 200

    user.is_active = False
    user.save(update_fields=["is_active"])
    assert client.get(ME_URL).status_code == 204
    user.is_active = True
    user.save(update_fields=["is_active"])

    assert client.get(ME_URL).status_code == 204
