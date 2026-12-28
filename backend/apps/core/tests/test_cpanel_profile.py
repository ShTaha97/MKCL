"""H-01: the cPanel profile (D-108..D-113): no Redis, no S3, no workers."""

import datetime
import hashlib
import importlib
import os
import stat
import sys
import threading
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from cryptography.fernet import Fernet
from django.conf import settings as django_settings
from django.core.cache import cache
from django.core.exceptions import ImproperlyConfigured
from django.core.files.storage import FileSystemStorage, default_storage
from django.core.management import call_command
from django.db import connection, connections
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts import throttling
from apps.accounts.models import User
from apps.core import files, health, uploads

pytest_plugins = ["pytester"]

BACKEND_DIR = Path(__file__).resolve().parents[3]


def cpanel_env(media: Path) -> dict[str, str]:
    return {
        "MKCL_ENV_FILE": str(media / "no-such-file"),
        "DJANGO_SECRET_KEY": "a-long-test-only-secret-" * 3,
        "DJANGO_ALLOWED_HOSTS": "lab.example.com",
        "MKCL_SECRETS_KEY": Fernet.generate_key().decode(),
        "MKCL_MEDIA_ROOT": str(media),
    }


def load_cpanel(monkeypatch: pytest.MonkeyPatch, env: dict[str, str]) -> ModuleType:
    """The settings module as a fresh process with these variables would see it."""
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    package = importlib.import_module("config.settings")
    for module in ("base", "envfile", "prod", "cpanel"):
        monkeypatch.delitem(sys.modules, f"config.settings.{module}", raising=False)
        monkeypatch.delattr(package, module, raising=False)
    return importlib.import_module("config.settings.cpanel")


@pytest.fixture
def media(tmp_path: Path) -> Path:
    return tmp_path / "private"


@pytest.fixture
def profile(monkeypatch: pytest.MonkeyPatch, media: Path) -> ModuleType:
    return load_cpanel(monkeypatch, cpanel_env(media))


@pytest.fixture
def on_disk(settings: Any, profile: ModuleType) -> None:
    settings.STORAGES = profile.STORAGES


@pytest.fixture
def db_cache(settings: Any, profile: ModuleType) -> None:
    settings.CACHES = profile.CACHES
    call_command("createcachetable", verbosity=0)
    cache.clear()


def test_the_profile_needs_no_redis_s3_or_workers(
    profile: ModuleType, media: Path
) -> None:
    assert profile.DEBUG is False
    assert profile.MKCL_JOBS_BACKEND == "cron"
    assert profile.CELERY_TASK_ALWAYS_EAGER is True
    assert profile.CELERY_BROKER_URL == "memory://"
    assert profile.CACHES["default"]["BACKEND"] == "apps.core.cache.DatabaseCache"
    assert profile.STORAGES["default"]["OPTIONS"]["location"] == str(media)
    assert profile.MKCL_HEALTH_CHECKS == ("database", "storage")
    assert profile.SECURE_PROXY_SSL_HEADER is None
    assert profile.SESSION_COOKIE_SECURE is True
    # Database sessions, as everywhere.
    assert not hasattr(profile, "SESSION_ENGINE")


@pytest.mark.parametrize("folder", ["", "relative/media", "/home/u/public_html/media"])
def test_an_unsafe_media_folder_stops_the_start(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, folder: str
) -> None:
    env = cpanel_env(tmp_path) | {"MKCL_MEDIA_ROOT": folder}

    with pytest.raises(ImproperlyConfigured):
        load_cpanel(monkeypatch, env)


def test_the_environment_file_is_read_and_real_variables_win(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    env_file = tmp_path / ".env.cpanel"
    env_file.write_text("MKCL_PROBE_A=file\nMKCL_PROBE_B=file\n", encoding="utf-8")
    monkeypatch.setenv("MKCL_PROBE_B", "real")
    monkeypatch.setenv("MKCL_PROBE_A", "")
    monkeypatch.delenv("MKCL_PROBE_A")

    load_cpanel(monkeypatch, cpanel_env(tmp_path) | {"MKCL_ENV_FILE": str(env_file)})

    assert os.environ.pop("MKCL_PROBE_A") == "file"
    assert os.environ["MKCL_PROBE_B"] == "real"


def test_the_deployment_check_passes_in_a_fresh_process(
    monkeypatch: pytest.MonkeyPatch, pytester: pytest.Pytester, media: Path
) -> None:
    for name, value in cpanel_env(media).items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("DJANGO_SETTINGS_MODULE", "config.settings.cpanel")

    result = pytester.run(
        sys.executable, BACKEND_DIR / "manage.py", "check", "--deploy"
    )

    assert result.ret == 0, result.stderr.str()


@pytest.mark.django_db
def test_health_checks_only_what_the_profile_uses(
    monkeypatch: pytest.MonkeyPatch,
    settings: Any,
    profile: ModuleType,
    on_disk: None,
) -> None:
    def unused(*args: Any) -> bool:
        raise AssertionError("not part of this profile")

    monkeypatch.setattr(health, "check_redis", unused)
    monkeypatch.setattr(health, "storage_client", unused)
    settings.MKCL_HEALTH_CHECKS = profile.MKCL_HEALTH_CHECKS

    response = APIClient().get("/api/v1/health/")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "checks": {"database": "ok", "storage": "ok"},
    }


@pytest.mark.django_db
def test_health_reports_a_media_folder_that_cannot_be_used(
    settings: Any, profile: ModuleType, media: Path
) -> None:
    media.write_text("a file where the folder should be", encoding="utf-8")
    settings.STORAGES = profile.STORAGES
    settings.MKCL_HEALTH_CHECKS = profile.MKCL_HEALTH_CHECKS

    response = APIClient().get("/api/v1/health/")

    assert response.status_code == 503
    assert response.json()["checks"]["storage"] == "error"


@pytest.mark.django_db
def test_a_server_file_is_stored_privately_and_streamed(
    on_disk: None, media: Path
) -> None:
    assert isinstance(default_storage, FileSystemStorage)

    stored = files.store_bytes(b"%PDF-1.7 report", name="تقرير.pdf", kind="pdf")

    path = media / stored.storage_key
    assert path.read_bytes() == b"%PDF-1.7 report"
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    response = files.stream_file(stored)
    assert response.getvalue() == b"%PDF-1.7 report"
    assert response["Cache-Control"] == "private, no-store"


@pytest.mark.django_db
def test_a_chunked_upload_works_on_disk_and_leaves_no_parts(
    settings: Any, on_disk: None, media: Path
) -> None:
    settings.MKCL_UPLOAD_PART_BYTES = 8
    user = User.objects.create_user("nora")
    data = b"%PDF-1.7\n" + b"x" * 20
    session = uploads.start_upload(
        user,
        name="a.pdf",
        size=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        kind="pdf",
    )
    for index in range(session.part_count):
        uploads.receive_part(user, session.pk, index, data[index * 8 : index * 8 + 8])

    stored, created = uploads.complete_upload(user, session.pk)

    assert created
    with default_storage.open(stored.storage_key, "rb") as handle:
        assert handle.read() == data
    assert not (media / "uploads" / str(session.pk)).exists()


@pytest.mark.django_db
def test_expired_parts_are_removed_from_disk(on_disk: None, media: Path) -> None:
    user = User.objects.create_user("nora")
    session = uploads.start_upload(
        user, name="a.pdf", size=4, sha256="0" * 64, kind="pdf"
    )
    uploads.receive_part(user, session.pk, 0, b"%PDF")
    type(session).objects.update(created_at=timezone.now() - datetime.timedelta(days=1))

    assert uploads.cleanup_expired_uploads() == 1

    assert not (media / "uploads" / str(session.pk)).exists()


def expiry(key: str) -> datetime.datetime:
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT expires FROM django_cache WHERE cache_key = %s",
            [cache.make_key(key)],
        )
        row = cursor.fetchone()
    assert row is not None
    value: datetime.datetime = row[0]
    return value


@pytest.mark.django_db
def test_counting_on_the_database_cache_keeps_the_expiry(db_cache: None) -> None:
    cache.add("counter", 0, timeout=900)
    before = expiry("counter")

    assert cache.incr("counter") == 1
    assert cache.incr("counter", 2) == 3

    assert cache.get("counter") == 3
    assert expiry("counter") == before
    with pytest.raises(ValueError, match="not found"):
        cache.incr("missing")


@pytest.mark.django_db(transaction=True)
def test_concurrent_counts_are_not_lost(db_cache: None) -> None:
    cache.add("counter", 0, timeout=900)

    def count() -> None:
        try:
            for _ in range(10):
                cache.incr("counter")
        finally:
            connections.close_all()

    threads = [threading.Thread(target=count) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert cache.get("counter") == 40


@pytest.mark.django_db
def test_throttling_locks_and_clears_on_the_database_cache(db_cache: None) -> None:
    limit, wait = django_settings.MKCL_LOGIN_THROTTLES["user_ip"]
    for _ in range(limit - 1):
        assert throttling.record_failure("nora", "203.0.113.7", None) is None
    assert throttling.check("nora", "203.0.113.7", None) is None

    assert throttling.record_failure("nora", "203.0.113.7", None) == wait

    assert throttling.check("nora", "203.0.113.7", None) == pytest.approx(wait, abs=5)
    user = User.objects.create_user("nora")
    throttling.record_success("nora", "203.0.113.7", user)
    assert throttling.check("nora", "203.0.113.7", None) is None


@pytest.fixture
def spa(settings: Any, profile: ModuleType, tmp_path: Path) -> Path:
    build = tmp_path / "frontend_dist"
    (build / "assets").mkdir(parents=True)
    (build / "index.html").write_text("<div id=root></div>", encoding="utf-8")
    (build / "assets" / "index-Ab12Cd34.js").write_text("app", encoding="utf-8")
    (tmp_path / "static").mkdir()
    settings.STATIC_ROOT = tmp_path / "static"
    settings.MKCL_FRONTEND_DIR = build
    settings.ROOT_URLCONF = "apps.core.tests.spa_urls"
    settings.MIDDLEWARE = profile.MIDDLEWARE
    settings.WHITENOISE_ROOT = build
    settings.WHITENOISE_IMMUTABLE_FILE_TEST = profile.WHITENOISE_IMMUTABLE_FILE_TEST
    return build


@pytest.mark.parametrize("path", ["/", "/login", "/admin/users/3"])
def test_page_addresses_get_the_frontend(spa: Path, path: str) -> None:
    response = APIClient().get(path)

    assert response.status_code == 200
    assert response.content == b"<div id=root></div>"
    assert response["Cache-Control"] == "no-cache"


def test_built_assets_are_served_and_kept_by_browsers(spa: Path) -> None:
    response = APIClient().get("/assets/index-Ab12Cd34.js")

    assert response.status_code == 200
    assert response.getvalue() == b"app"
    assert "immutable" in response["Cache-Control"]


@pytest.mark.django_db
@pytest.mark.parametrize("path", ["/api/v1/nothing/", "/assets/gone.js", "/static/x"])
def test_the_fallback_does_not_hide_missing_files_or_api_paths(
    spa: Path, path: str
) -> None:
    response = APIClient().get(path)

    assert response.status_code == 404
    assert b"id=root" not in response.content


def test_a_missing_build_says_so(spa: Path) -> None:
    (spa / "index.html").unlink()

    assert APIClient().get("/login").status_code == 503
