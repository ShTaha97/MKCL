"""Settings shared by every environment. Values come from environment variables."""

from pathlib import Path
from typing import Any

import environ

env = environ.Env()

BASE_DIR = Path(__file__).resolve().parents[2]

# Obviously insecure fallback for dev and test only; prod.py refuses it.
SECRET_KEY = env.str("DJANGO_SECRET_KEY", default="dev-insecure-change-me")
DEBUG = False
# Fernet keys for the secrets store, comma-separated: the first encrypts, all
# decrypt (D-053). Deliberately not derived from SECRET_KEY.
MKCL_SECRETS_KEY: list[str] = [
    key.strip() for key in env.list("MKCL_SECRETS_KEY", default=[]) if key.strip()
]
ALLOWED_HOSTS = env.list(
    "DJANGO_ALLOWED_HOSTS", default=["localhost", "127.0.0.1", "backend"]
)

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "drf_spectacular",
    "storages",
    "apps.core",
    "apps.accounts",
    "apps.access",
    "apps.notifications",
    "apps.master",
    "apps.barcode",
    "apps.verify",
    "apps.legacy",
    "apps.settlement",
    "apps.ai",
    "apps.lab",
    "apps.soil",
    "apps.receipts",
    "apps.concrete",
    "apps.samples",
    "apps.compaction",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    # Everything under /api/, before sessions, CSRF and authentication.
    "apps.core.middleware.RequestGuardMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "apps.accounts.middleware.SessionPolicyMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

# PostgreSQL. The port is the one inside the compose network, not the host mapping.
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": env.str("POSTGRES_DB", default="mkcl"),
        "USER": env.str("POSTGRES_USER", default="mkcl"),
        "PASSWORD": env.str("POSTGRES_PASSWORD", default=""),
        "HOST": env.str("POSTGRES_HOST", default="db"),
        "PORT": 5432,
        "CONN_MAX_AGE": 60,
        "CONN_HEALTH_CHECKS": True,
        "ATOMIC_REQUESTS": False,
        "OPTIONS": {"connect_timeout": 5},
    }
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Redis: cache and Celery use separate databases.
REDIS_URL = env.str("REDIS_URL", default="redis://redis:6379/1")
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": REDIS_URL,
    }
}

CELERY_BROKER_URL = env.str("CELERY_BROKER_URL", default="redis://redis:6379/0")
CELERY_RESULT_BACKEND = env.str("CELERY_RESULT_BACKEND", default=CELERY_BROKER_URL)
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True
CELERY_TASK_ACKS_LATE = True
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
CELERY_TIMEZONE = "Asia/Riyadh"
CELERY_BEAT_SCHEDULE: dict[str, dict[str, Any]] = {
    "cleanup-expired-uploads": {
        "task": "apps.core.tasks.cleanup_expired_uploads",
        "schedule": 15 * 60.0,
    },
}

# Background jobs (D-111): "celery" (Docker/VPS) or "cron" (cPanel, see
# apps/core/jobs.py). CELERY_BEAT_SCHEDULE is the periodic job list for both.
MKCL_JOBS_BACKEND = env.str("MKCL_JOBS_BACKEND", default="celery")
# cron only: no new queued job is started after this long in one run.
MKCL_JOBS_MAX_SECONDS = 50

# Services that /api/v1/health/ checks.
MKCL_HEALTH_CHECKS: tuple[str, ...] = ("database", "redis", "storage")
# True where Django itself serves the built frontend (config/spa.py).
MKCL_SERVE_SPA = False
# The built frontend (the contents of frontend/dist), for those hosts.
MKCL_FRONTEND_DIR = Path(
    env.str("MKCL_FRONTEND_DIR", default=str(BASE_DIR / "frontend_dist"))
).resolve()

# Files: private objects in an S3-compatible store (D-021, D-025).
S3_BUCKET = env.str("S3_BUCKET", default="mkcl-files")
STORAGES: dict[str, dict[str, Any]] = {
    "default": {
        "BACKEND": "storages.backends.s3.S3Storage",
        "OPTIONS": {
            "bucket_name": S3_BUCKET,
            "endpoint_url": env.str("S3_ENDPOINT_URL", default="http://s3:8333"),
            "access_key": env.str("S3_ACCESS_KEY", default=""),
            "secret_key": env.str("S3_SECRET_KEY", default=""),
            "region_name": env.str("S3_REGION", default="us-east-1"),
            "default_acl": None,
            "querystring_auth": True,
            "querystring_expire": 300,
            "file_overwrite": False,
            "addressing_style": "path",
            "signature_version": "s3v4",
            # Larger downloads are buffered on disk, not in memory.
            "max_memory_size": 8 * 1024 * 1024,
        },
    },
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
    },
}
# Chunked upload (spec §5.2, D-058).
MKCL_UPLOAD_PART_BYTES = 4 * 1024 * 1024
MKCL_UPLOAD_MAX_BYTES = 80 * 1024 * 1024
MKCL_UPLOAD_TTL_SECONDS = 3600
# Unfinished uploads one user may have open at once (abuse limit).
MKCL_UPLOAD_MAX_OPEN = 5
# Largest request body (spec §2.4), checked by RequestGuardMiddleware.
MKCL_MAX_BODY_BYTES = 16 * 1024 * 1024
# What Django holds in memory for a non-file body: above one upload part, below
# the limit above.
DATA_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024

# What a report's QR code opens: the token is added at the end (spec §4.3).
MKCL_VERIFY_URL = env.str(
    "MKCL_VERIFY_URL",
    default="https://lab.majazalkhalig.com.sa/mkcl-lab/v.php?n=",
)

# Public verification (D-013): wrong codes one address may try per clock hour
# before it gets 429, and the enquiry line under the page (empty: none).
MKCL_VERIFY_MAX_MISSES = 120
MKCL_VERIFY_CONTACT = env.str("MKCL_VERIFY_CONTACT", default="")

# In-app notifications kept per user (D-064).
MKCL_NOTIFICATIONS_KEEP = 100

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

AUTH_USER_MODEL = "accounts.User"
# New passwords use PBKDF2. The second entry only verifies hashes imported from the
# old PHP system, which are upgraded on the next sign-in (D-041).
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    "apps.accounts.hashers.LegacyPhpBcryptHasher",
]

# 8 to 200 characters, not common, numeric or username-like (D-040).
_DJANGO_VALIDATORS = "django.contrib.auth.password_validation"
AUTH_PASSWORD_VALIDATORS: list[dict[str, Any]] = [
    {
        "NAME": f"{_DJANGO_VALIDATORS}.UserAttributeSimilarityValidator",
        "OPTIONS": {"user_attributes": ("username", "display_name", "email")},
    },
    {
        "NAME": f"{_DJANGO_VALIDATORS}.MinimumLengthValidator",
        "OPTIONS": {"min_length": 8},
    },
    {
        "NAME": "apps.accounts.validators.MaximumLengthValidator",
        "OPTIONS": {"max_length": 200},
    },
    {"NAME": f"{_DJANGO_VALIDATORS}.CommonPasswordValidator"},
    {"NAME": f"{_DJANGO_VALIDATORS}.NumericPasswordValidator"},
]

# Arabic first (D-007).
LANGUAGE_CODE = "ar"
LANGUAGES = [("ar", "العربية"), ("en", "English")]
TIME_ZONE = "Asia/Riyadh"
USE_I18N = True
USE_TZ = True

SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"

# Same-origin only (D-008).
SESSION_COOKIE_NAME = "mkcl_session"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
# The frontend reads this cookie to send it back in the X-CSRFToken header.
CSRF_COOKIE_HTTPONLY = False
CSRF_FAILURE_VIEW = "apps.core.api.exceptions.csrf_failure"

# Session limits (spec §3.4), enforced by SessionPolicyMiddleware. Django's own
# expiry is only a backstop.
MKCL_SESSION_IDLE_SECONDS = 12 * 3600
MKCL_SESSION_ABSOLUTE_SECONDS = 72 * 3600
SESSION_COOKIE_AGE = MKCL_SESSION_ABSOLUTE_SECONDS

# Failed sign-ins: counter -> (limit, seconds locked).
MKCL_LOGIN_THROTTLES: dict[str, tuple[int, int]] = {
    "user_ip": (5, 300),
    "account": (20, 900),
    "ip": (30, 900),
    "global": (500, 300),
}

# Deny by default (D-003).
REST_FRAMEWORK = {
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.SessionAuthentication"
    ],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "EXCEPTION_HANDLER": "apps.core.api.exceptions.exception_handler",
    "PAGE_SIZE": 50,
}

SPECTACULAR_SETTINGS = {
    "TITLE": "MKCL One API",
    "VERSION": "0.1.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
    # Tags and operation ids come from the path after /api/v<n>/, so the generated
    # client is split per resource (health/, reports/ …) instead of one "v1" file.
    "SCHEMA_PATH_PREFIX": r"/api/v[0-9]+",
    # Several fields share the ok/error choices; give that enum one stable name.
    "ENUM_NAME_OVERRIDES": {
        "HealthStateEnum": "apps.core.api.serializers.STATES",
        # Two different fields are called `kind`.
        "KindEnum": "apps.core.models.FileKind",
        "CustomerKindEnum": "apps.master.api.serializers.CUSTOMER_KINDS",
        "ReportStatusEnum": "apps.barcode.api.serializers.REPORT_STATUSES",
        # Soil choices whose field names (state, level, status) other apps use too.
        # Keep the names the generated client had before the soil enums arrived.
        "LevelEnum": "apps.lab.models.AlertLevel",
        "StateEnum": "apps.barcode.models.BulkState",
        "SoilStopStateEnum": "apps.soil.models.StopState",
        "SoilLogLevelEnum": "apps.soil.models.LogLevel",
        "SoilLogStatusEnum": "apps.soil.models.LogStatus",
        "SoilStageEnum": "apps.soil.models.Stage",
        "PayStatusEnum": "apps.soil.models.PayStatus",
        "SlotEnum": "apps.soil.models.PhotoSlot",
        # Settlement calculation sets: auto or manual (soil office).
        "ModeEnum": "apps.settlement.models.CalcMode",
        "FootingKindEnum": "apps.settlement.api.serializers.KINDS",
        # Level receipts (P8): names of their own, so the soil names stay.
        "ReceiptKindEnum": "apps.receipts.models.Kind",
        "ReceiptStateEnum": "apps.receipts.models.State",
        "ReceiptSourceEnum": "apps.receipts.models.Source",
        "ReceiptPayStatusEnum": "apps.receipts.models.PayStatus",
        "ReceiptPhotoSlotEnum": "apps.receipts.models.PhotoSlot",
        # Compaction (P10).
        "CompactionStateEnum": "apps.compaction.models.State",
        "CompactionSourceEnum": "apps.compaction.models.Source",
        "CompactionTemplateEnum": "apps.compaction.models.Template",
        "CompactionMaterialEnum": "apps.compaction.models.Material",
        "CompactionContractTypeEnum": "apps.compaction.models.ContractType",
        "CompactionSampleTypeEnum": "apps.compaction.models.SampleType",
        # Concrete (P11).
        "PourStateEnum": "apps.concrete.models.State",
        "PourShapeEnum": "apps.concrete.models.Shape",
        "PourPathEnum": "apps.concrete.models.Path",
        "PourPhotoStageEnum": "apps.concrete.models.PhotoStage",
        "AgeReportStatusEnum": "apps.concrete.models.ReportStatus",
        # Lab samples (P9).
        "SampleStateEnum": "apps.samples.models.State",
        "SampleTypeEnum": "apps.samples.models.SampleType",
        "SamplePayStatusEnum": "apps.samples.models.PayStatus",
        "SampleDeliveryEnum": "apps.samples.models.Delivery",
        "SampleSentByEnum": "apps.samples.models.SentBy",
        "SampleMaterialSourceEnum": "apps.samples.models.MaterialSource",
        "SampleReceivedModeEnum": "apps.samples.models.ReceivedMode",
        "SampleExtraStateEnum": "apps.samples.models.ExtraState",
    },
}

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "plain": {"format": "%(asctime)s %(levelname)s %(name)s %(message)s"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "plain"},
    },
    "root": {
        "handlers": ["console"],
        "level": env.str("DJANGO_LOG_LEVEL", default="INFO"),
    },
}
