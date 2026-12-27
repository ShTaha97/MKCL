"""Shared helpers for the accounts tests (P1-T02, written first by Opus).

Contract fixed here:
- Every time-based rule reads `apps.accounts.clock.now()` (epoch seconds, float),
  looked up through the module at call time, so tests can move time.
- Throttle counters live in the Django cache. Tests use a local-memory cache
  (config/settings/test.py), which is cleared before each test.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

CSRF_URL = "/api/v1/auth/csrf/"
LOGIN_URL = "/api/v1/auth/login/"
LOGOUT_URL = "/api/v1/auth/logout/"
ME_URL = "/api/v1/auth/me/"
PASSWORD_URL = "/api/v1/auth/password/"  # noqa: S105 (a URL)

GOOD = "Sand-Dune-Tower-7"


@dataclass
class FakeClock:
    now: float = 1_800_000_000.0

    def advance(self, seconds: float) -> None:
        self.now += seconds


@pytest.fixture(autouse=True)
def clock(monkeypatch: pytest.MonkeyPatch) -> FakeClock:
    fake = FakeClock()
    monkeypatch.setattr("apps.accounts.clock.now", lambda: fake.now)
    return fake


@pytest.fixture(autouse=True)
def _clear_cache() -> Iterator[None]:
    cache.clear()
    yield
    cache.clear()


def browser(ip: str = "198.51.100.7") -> APIClient:
    """A client that, like a browser, must send the CSRF token on writes."""
    return APIClient(enforce_csrf_checks=True, REMOTE_ADDR=ip)


def post(client: APIClient, url: str, data: dict[str, Any] | None = None) -> Any:
    """POST with the current CSRF cookie, as the frontend's apiFetch does."""
    if "csrftoken" not in client.cookies:
        assert client.get(CSRF_URL).status_code == 204
    token = client.cookies["csrftoken"].value
    response: Any = client.post(url, data or {}, format="json", HTTP_X_CSRFTOKEN=token)
    return response


def login(client: APIClient, identifier: str, password: str) -> Any:
    return post(client, LOGIN_URL, {"login": identifier, "password": password})
