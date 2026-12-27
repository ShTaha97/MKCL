"""Automated tests (compose stack, separate test database)."""

from cryptography.fernet import Fernet

from .base import *  # noqa: F403

DEBUG = False

# A throwaway key for each test process.
MKCL_SECRETS_KEY = [Fernet.generate_key().decode()]

CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True

# Fast and insecure on purpose: tests only.
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.MD5PasswordHasher",
    "apps.accounts.hashers.LegacyPhpBcryptHasher",
]

# Throttle counters and other cache data stay in memory: tests clear the cache and
# must never touch the development Redis.
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
