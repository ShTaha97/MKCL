"""cPanel shared hosting through "Setup Python App" (D-108..D-113).

Production rules plus: PostgreSQL; no Redis (database cache, sessions and
throttles); no workers (cron jobs); uploads in a private folder on disk; the
built frontend served by the app itself. Guide: docs/deploy-cpanel.md.
"""

from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

# envfile must be first (imports in one statement run in order): it fills the
# environment that the production settings read.
from . import envfile, prod
from .base import (
    DATABASES,
    LOGGING,
    MIDDLEWARE,
    MKCL_FRONTEND_DIR,
    STATIC_ROOT,
    STORAGES,
    env,
)

# Everything production sets, then this host's differences.
globals().update({name: value for name, value in vars(prod).items() if name.isupper()})
MKCL_ENV_FILE = envfile.ENV_FILE

DATABASES = {
    "default": {
        **DATABASES["default"],
        "HOST": env.str("POSTGRES_HOST", default="localhost"),
        "PORT": env.int("POSTGRES_PORT", default=5432),
    }
}

# Jobs (D-111).
MKCL_JOBS_BACKEND = "cron"
# A stray `.delay()` runs inside the request instead of looking for a broker.
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True
CELERY_BROKER_URL = "memory://"
CELERY_RESULT_BACKEND = None
# Cron mails whatever a run prints: no line for every task that succeeds.
LOGGING = {**LOGGING, "loggers": {"celery.app.trace": {"level": "WARNING"}}}

# Cache (D-113). Sessions are already in the database.
CACHES = {
    "default": {
        "BACKEND": "apps.core.cache.DatabaseCache",
        "LOCATION": "django_cache",
        # Well above the default 300, so that throttle locks are not culled.
        "OPTIONS": {"MAX_ENTRIES": 10_000},
    }
}
MKCL_HEALTH_CHECKS = ("database", "storage")

# Files (D-112): private, outside the web root, served only through the app.
_media = env.str("MKCL_MEDIA_ROOT", default="")
if not _media or not Path(_media).is_absolute():
    raise ImproperlyConfigured("MKCL_MEDIA_ROOT must be an absolute folder path")
MKCL_MEDIA_ROOT = Path(_media).resolve()
if "public_html" in MKCL_MEDIA_ROOT.parts or any(
    MKCL_MEDIA_ROOT.is_relative_to(public)
    for public in (MKCL_FRONTEND_DIR, STATIC_ROOT)
):
    raise ImproperlyConfigured("MKCL_MEDIA_ROOT must not be a publicly served folder")
STORAGES = {
    **STORAGES,
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
        "OPTIONS": {
            "location": str(MKCL_MEDIA_ROOT),
            "file_permissions_mode": 0o600,
            "directory_permissions_mode": 0o700,
        },
    },
}

# Static files and the frontend, through WhiteNoise.
MKCL_SERVE_SPA = True
MIDDLEWARE = [
    MIDDLEWARE[0],  # SecurityMiddleware stays first.
    "whitenoise.middleware.WhiteNoiseMiddleware",
    *MIDDLEWARE[1:],
]
# The build's other files (assets/, icons) at the site root. Read at start-up.
WHITENOISE_ROOT = MKCL_FRONTEND_DIR if MKCL_FRONTEND_DIR.is_dir() else None
# Vite puts a content hash in these names, so browsers may keep them for ever.
WHITENOISE_IMMUTABLE_FILE_TEST = r"^/assets/.+-[A-Za-z0-9_-]{8}\.\w+$"

# Apache handles TLS itself and Passenger reports https, so a client's
# X-Forwarded-Proto is not believed unless the host has a proxy in front.
SECURE_PROXY_SSL_HEADER = (
    ("HTTP_X_FORWARDED_PROTO", "https")
    if env.bool("DJANGO_TRUST_X_FORWARDED_PROTO", default=False)
    else None
)
SECURE_SSL_REDIRECT = env.bool("DJANGO_SECURE_SSL_REDIRECT", default=True)
