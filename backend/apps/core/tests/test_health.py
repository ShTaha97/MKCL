"""P0-T04 acceptance tests for GET /api/v1/health/ (written first, by Opus).

The health endpoint reports whether the backend can reach its three dependencies:
PostgreSQL, Redis and the S3 object store. It is public (load balancers and
compose healthchecks call it), never cached, and never leaks error details.
"""

import pytest
from rest_framework.test import APIClient

from apps.core import health

URL = "/api/v1/health/"

pytestmark = pytest.mark.django_db


@pytest.fixture
def client() -> APIClient:
    return APIClient()


def test_health_ok_against_real_services(client: APIClient) -> None:
    """Integration: the compose stack (db, redis, s3) must be up for this test."""
    response = client.get(URL)

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "checks": {"database": "ok", "redis": "ok", "storage": "ok"},
    }


def test_health_needs_no_authentication(client: APIClient) -> None:
    response = client.get(URL)

    assert response.status_code != 401
    assert response.status_code != 403


def test_health_is_never_cached(client: APIClient) -> None:
    response = client.get(URL)

    assert "no-store" in response["Cache-Control"]


@pytest.mark.parametrize("failing", ["database", "redis", "storage"])
def test_health_reports_503_when_a_dependency_fails(
    client: APIClient, monkeypatch: pytest.MonkeyPatch, failing: str
) -> None:
    checks = {
        "database": "check_database",
        "redis": "check_redis",
        "storage": "check_storage",
    }

    def boom() -> bool:
        raise ConnectionError("secret-internal-detail")

    monkeypatch.setattr(health, checks[failing], boom)

    response = client.get(URL)

    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "error"
    assert body["checks"][failing] == "error"
    for other in set(checks) - {failing}:
        assert body["checks"][other] == "ok"
    # Internal error details must never reach the client.
    assert "secret-internal-detail" not in response.content.decode()


def test_health_only_allows_get(client: APIClient) -> None:
    response = client.post(URL)

    assert response.status_code in (403, 405)


def test_storage_client_is_built_once_per_process() -> None:
    """Regression (P0-T07): a new boto3 session per health call cost ~0.2 s of CPU
    and made the endpoint slow under concurrent requests."""
    assert health.storage_client() is health.storage_client()
