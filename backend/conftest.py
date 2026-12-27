"""Project-wide test setup.

D-061: every write request to /api/ must carry `X-MKCL: 1`, as the frontend's
apiFetch sends it. Test clients send it by default so that every other test
speaks like the real frontend; the request-guard tests remove it on purpose by
passing HTTP_X_MKCL="".
"""

from collections.abc import Callable, Iterator
from typing import Any

import pytest
from django.test.client import RequestFactory


@pytest.fixture(autouse=True)
def _frontend_header(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    original: Callable[..., dict[str, Any]] = vars(RequestFactory)["_base_environ"]

    def with_header(self: RequestFactory, **request: Any) -> dict[str, Any]:
        return original(self, **{"HTTP_X_MKCL": "1", **request})

    monkeypatch.setattr(RequestFactory, "_base_environ", with_header)
    yield
