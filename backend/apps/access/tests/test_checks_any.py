"""`requires_any` and `requires_to_write` (D-091, D-097)."""

from typing import Any

import pytest
from django.contrib.auth.models import AnonymousUser
from rest_framework.test import APIRequestFactory
from rest_framework.views import APIView

from apps.access.checks import requires_any, requires_to_write
from apps.accounts.models import User

from .conftest import grant

pytestmark = pytest.mark.django_db


def allows(permission: Any, user: User | AnonymousUser, method: str = "get") -> bool:
    request: Any = getattr(APIRequestFactory(), method)("/")
    request.user = user
    return bool(permission().has_permission(request, APIView()))


def test_requires_any_needs_one_of_the_codes() -> None:
    either = requires_any("barcode.access", "lab.access")
    huda = User.objects.create_user("huda")
    assert not allows(either, huda)
    assert not allows(either, AnonymousUser())
    grant(huda, "lab_access")
    assert allows(either, User.objects.get(pk=huda.pk))


def test_requires_to_write_leaves_reading_alone() -> None:
    writes = requires_to_write("master.plot.edit")
    huda = User.objects.create_user("huda")
    assert allows(writes, huda)
    assert not allows(writes, huda, "post")
    assert not allows(writes, huda, "delete")


def test_unknown_codes_fail_loudly() -> None:
    with pytest.raises(ValueError, match="Unknown"):
        requires_any("barcode.acess")
    with pytest.raises(ValueError, match="Unknown"):
        requires_to_write("master.plot.write")
    with pytest.raises(ValueError, match="at least one"):
        requires_any()
