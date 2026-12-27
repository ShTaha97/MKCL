"""P0-T04 acceptance tests for project-wide foundations (written first, by Opus).

These lock in decisions that are expensive to change later:
custom user model before the first migration (D-003), deny-by-default API (D-003),
Arabic-first i18n (D-007), session auth only (D-008), S3 storage (D-021/D-025),
Celery (D-010) and a generated OpenAPI schema (D-017).
"""

import json
from pathlib import Path

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.management import call_command


def test_custom_user_model_is_in_place() -> None:
    assert settings.AUTH_USER_MODEL == "accounts.User"
    assert get_user_model()._meta.label == "accounts.User"


def test_api_denies_by_default_and_uses_sessions_only() -> None:
    drf = settings.REST_FRAMEWORK
    assert drf["DEFAULT_PERMISSION_CLASSES"] == [
        "rest_framework.permissions.IsAuthenticated"
    ]
    assert drf["DEFAULT_AUTHENTICATION_CLASSES"] == [
        "rest_framework.authentication.SessionAuthentication"
    ]
    assert drf["DEFAULT_SCHEMA_CLASS"] == "drf_spectacular.openapi.AutoSchema"


def test_arabic_first_i18n() -> None:
    assert settings.LANGUAGE_CODE == "ar"
    assert [code for code, _ in settings.LANGUAGES] == ["ar", "en"]
    assert settings.TIME_ZONE == "Asia/Riyadh"
    assert settings.USE_TZ is True
    assert settings.USE_I18N is True


def test_debug_is_off_under_tests() -> None:
    assert settings.DEBUG is False


def test_no_cors_package_installed() -> None:
    # D-008: same-origin only.
    assert "corsheaders" not in settings.INSTALLED_APPS


@pytest.mark.django_db
def test_default_storage_is_s3_and_round_trips() -> None:
    """Integration: needs the compose `s3` service and bucket."""
    assert default_storage.__class__.__name__ == "S3Storage"

    name = default_storage.save("tests/p0-t04-probe.txt", ContentFile(b"mkcl"))
    try:
        with default_storage.open(name) as fh:
            assert fh.read() == b"mkcl"
    finally:
        default_storage.delete(name)
    assert not default_storage.exists(name)


def test_files_are_private_by_default() -> None:
    storage_options = settings.STORAGES["default"]["OPTIONS"]
    assert storage_options.get("default_acl") in (None, "private")
    assert storage_options.get("querystring_auth") is True
    assert storage_options.get("file_overwrite") is False


def test_celery_runs_tasks_eagerly_in_tests() -> None:
    from apps.core.tasks import ping

    assert ping.delay().get(timeout=5) == "pong"


def test_celery_queues_match_architecture() -> None:
    from config.celery import app

    queues = {q.name for q in app.conf.task_queues}
    assert queues == {"default", "pdf", "ai"}
    assert app.conf.task_default_queue == "default"


def test_each_celery_queue_has_its_own_route() -> None:
    """Regression (found in P0-T04 review): queues sharing one exchange/routing key
    deliver every message to all of them, so a PDF job would also run as AI work."""
    from config.celery import app

    routes = {(q.exchange.name, q.routing_key) for q in app.conf.task_queues}
    assert routes == {("default", "default"), ("pdf", "pdf"), ("ai", "ai")}


def test_openapi_schema_generates_and_lists_health(tmp_path: Path) -> None:
    out = tmp_path / "schema.json"
    call_command(
        "spectacular", "--file", str(out), "--format", "openapi-json", "--validate"
    )

    schema = json.loads(out.read_text(encoding="utf-8"))
    assert schema["openapi"].startswith("3.")
    assert "/api/v1/health/" in schema["paths"]
    assert schema["info"]["title"] == "MKCL One API"


@pytest.mark.django_db
def test_no_missing_migrations() -> None:
    call_command("makemigrations", "--check", "--dry-run", verbosity=0)
