"""P4-T01 on the cPanel profile (D-108..D-113, D-121): the printed address is
answered by the verifier, not by the frontend's catch-all, and the wrong-code
count works on the database cache."""

from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from django.core.cache import cache
from django.core.management import call_command
from rest_framework.test import APIClient

from apps.core.tests.test_cpanel_profile import cpanel_env, load_cpanel

pytestmark = pytest.mark.django_db

UNKNOWN = "0123456789abcdef0123"


@pytest.fixture
def profile(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> ModuleType:
    return load_cpanel(monkeypatch, cpanel_env(tmp_path / "private"))


@pytest.fixture
def cpanel_site(settings: Any, profile: ModuleType, tmp_path: Path) -> None:
    build = tmp_path / "frontend_dist"
    build.mkdir()
    (build / "index.html").write_text("<div id=root></div>", encoding="utf-8")
    (tmp_path / "static").mkdir()
    settings.STATIC_ROOT = tmp_path / "static"
    settings.MKCL_FRONTEND_DIR = build
    settings.ROOT_URLCONF = "apps.core.tests.spa_urls"
    settings.MIDDLEWARE = profile.MIDDLEWARE
    settings.WHITENOISE_ROOT = build
    settings.CACHES = profile.CACHES
    settings.SECURE_SSL_REDIRECT = False
    call_command("createcachetable", verbosity=0)
    cache.clear()


def test_the_printed_address_reaches_the_verifier(cpanel_site: None) -> None:
    client = APIClient(REMOTE_ADDR="203.0.113.20")
    response = client.get("/mkcl-lab/v.php", {"n": UNKNOWN})

    assert response.status_code == 404
    html = response.content.decode()
    assert "id=root" not in html
    assert "لم نجد تقريرًا معتمدًا بهذا الرمز." in html
    # Other page addresses still get the frontend.
    assert client.get("/mkcl-lab/other").content == b"<div id=root></div>"


def test_the_121st_request_is_refused_on_the_database_cache(cpanel_site: None) -> None:
    client = APIClient(REMOTE_ADDR="203.0.113.21")
    for _attempt in range(120):
        assert client.get("/mkcl-lab/v.php", {"n": UNKNOWN}).status_code == 404

    assert client.get("/mkcl-lab/v.php", {"n": UNKNOWN}).status_code == 429
    assert client.get(f"/api/v1/verify/{UNKNOWN}/").status_code == 429
