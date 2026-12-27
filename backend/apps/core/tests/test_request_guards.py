"""P1-T07: request guards (spec §2.4; D-060, D-061, D-062). Written first, by Opus.

Every request under /api/:
- body larger than settings.MKCL_MAX_BODY_BYTES (16 MiB, by Content-Length)
  -> 413 {"code": "request_too_large"};
- POST, PUT, PATCH and DELETE are refused with 403 {"code": "request_refused"}
  unless ALL hold: header `X-MKCL: 1`; `Sec-Fetch-Site`, when sent, is
  "same-origin" or "none"; `Origin`, when sent, equals this site's
  scheme://host. These checks run before authentication and CSRF.
- responses carry Cache-Control containing no-store, X-Content-Type-Options:
  nosniff, X-Robots-Tag: noindex, Referrer-Policy: same-origin,
  Content-Security-Policy: default-src 'none'; frame-ancestors 'none', and
  X-Frame-Options: DENY; never any Access-Control-Allow-* header (no CORS);
- an unknown path -> JSON 404 {"code": "not_found"};
- an unhandled exception -> JSON 500 {"code": "server_error", "detail": ...}
  without any internal detail (logged on the server instead).
"""

from typing import Any

import pytest
from django.test import Client

pytestmark = [pytest.mark.django_db, pytest.mark.urls("apps.core.tests.guard_urls")]

ECHO = "/api/v1/test-only/echo/"
HEALTH = "/api/v1/health/"


def browser(**headers: Any) -> Client:
    return Client(**headers)


def post(client: Client, **headers: Any) -> Any:
    return client.post(ECHO, data="{}", content_type="application/json", **headers)


# --- The custom header (D-061) --------------------------------------------------


def test_a_write_with_the_header_passes() -> None:
    assert post(browser()).status_code == 200


@pytest.mark.parametrize("value", ["", "0", "true"])
def test_a_write_without_the_header_is_refused(value: str) -> None:
    response = post(browser(), HTTP_X_MKCL=value)
    assert response.status_code == 403
    assert response.json()["code"] == "request_refused"


@pytest.mark.parametrize("method", ["put", "patch", "delete"])
def test_every_write_method_is_guarded(method: str) -> None:
    response = getattr(browser(), method)(ECHO, HTTP_X_MKCL="")
    assert response.status_code == 403


def test_reads_need_no_header() -> None:
    assert browser().get(HEALTH, HTTP_X_MKCL="").status_code in (200, 503)


def test_the_guard_runs_before_sign_in() -> None:
    response = browser().post(
        "/api/v1/auth/login/",
        data='{"login": "a", "password": "b"}',
        content_type="application/json",
        HTTP_X_MKCL="",
    )
    assert response.status_code == 403
    assert response.json()["code"] == "request_refused"


# --- Same origin ----------------------------------------------------------------


@pytest.mark.parametrize("site", ["same-origin", "none"])
def test_same_origin_fetch_metadata_passes(site: str) -> None:
    assert post(browser(), HTTP_SEC_FETCH_SITE=site).status_code == 200


@pytest.mark.parametrize("site", ["cross-site", "same-site"])
def test_cross_site_fetch_metadata_is_refused(site: str) -> None:
    response = post(browser(), HTTP_SEC_FETCH_SITE=site)
    assert response.status_code == 403
    assert response.json()["code"] == "request_refused"


def test_matching_origin_passes() -> None:
    response = post(browser(), HTTP_ORIGIN="http://testserver")
    assert response.status_code == 200


@pytest.mark.parametrize(
    "origin",
    [
        "https://evil.example",
        "http://testserver.evil.example",
        "null",
        "https://testserver",
    ],
)
def test_a_foreign_origin_is_refused(origin: str) -> None:
    response = post(browser(), HTTP_ORIGIN=origin)
    assert response.status_code == 403
    assert response.json()["code"] == "request_refused"


# --- Body size ------------------------------------------------------------------


def test_an_oversized_body_is_refused_before_it_is_read(settings: Any) -> None:
    settings.MKCL_MAX_BODY_BYTES = 1000
    response = browser().post(
        ECHO, data="x" * 1001, content_type="application/octet-stream"
    )
    assert response.status_code == 413
    assert response.json()["code"] == "request_too_large"


def test_a_body_at_the_limit_passes(settings: Any) -> None:
    settings.MKCL_MAX_BODY_BYTES = 1000
    body = '{"a": "' + "x" * 990 + '"}'
    assert len(body) <= 1000
    response = browser().post(ECHO, data=body, content_type="application/json")
    assert response.status_code == 200


def test_the_default_limit_is_16_mib() -> None:
    from django.conf import settings

    assert settings.MKCL_MAX_BODY_BYTES == 16 * 1024 * 1024


# --- Response headers -----------------------------------------------------------


@pytest.mark.parametrize("url", [HEALTH, "/api/v1/auth/me/", "/api/v1/nope/"])
def test_api_responses_carry_the_safety_headers(url: str) -> None:
    response = browser().get(url)
    assert "no-store" in response["Cache-Control"]
    assert response["X-Content-Type-Options"] == "nosniff"
    assert response["X-Robots-Tag"] == "noindex"
    assert response["Referrer-Policy"] == "same-origin"
    assert response["Content-Security-Policy"] == (
        "default-src 'none'; frame-ancestors 'none'"
    )
    assert response["X-Frame-Options"] == "DENY"


def test_refusals_carry_the_safety_headers_too() -> None:
    response = post(browser(), HTTP_X_MKCL="")
    assert "no-store" in response["Cache-Control"]
    assert response["X-Robots-Tag"] == "noindex"


def test_no_cors_even_when_asked() -> None:
    client = browser()
    preflight = client.options(
        ECHO,
        HTTP_ORIGIN="https://evil.example",
        HTTP_ACCESS_CONTROL_REQUEST_METHOD="POST",
    )
    plain = client.get(HEALTH, HTTP_ORIGIN="https://evil.example")
    for response in (preflight, plain):
        assert not [
            h for h in response.headers if h.lower().startswith("access-control-")
        ]


# --- JSON errors ----------------------------------------------------------------


def test_unknown_api_paths_are_a_json_404() -> None:
    response = browser().get("/api/v1/nope/")
    assert response.status_code == 404
    assert response["Content-Type"].startswith("application/json")
    assert response.json()["code"] == "not_found"


def test_a_crash_is_a_json_500_without_details(
    caplog: pytest.LogCaptureFixture,
) -> None:
    client = Client(raise_request_exception=False)
    response = client.get("/api/v1/test-only/crash/")
    assert response.status_code == 500
    assert response["Content-Type"].startswith("application/json")
    body = response.json()
    assert body["code"] == "server_error"
    assert "secret internal detail" not in response.content.decode()
    assert "secret internal detail" in caplog.text
