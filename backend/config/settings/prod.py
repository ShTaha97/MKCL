"""Production. Hosting is undecided (D-004), so everything comes from env vars."""

from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F403
from .base import MKCL_SECRETS_KEY, env

DEBUG = False

# No fallbacks here: a missing or development value stops the start.
SECRET_KEY = env.str("DJANGO_SECRET_KEY")
if not SECRET_KEY or SECRET_KEY.startswith("dev-insecure"):
    raise ImproperlyConfigured("DJANGO_SECRET_KEY must be a real secret in production")
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS")
if not MKCL_SECRETS_KEY:
    raise ImproperlyConfigured("MKCL_SECRETS_KEY must be set in production")

# TLS ends at the reverse proxy, which must set X-Forwarded-Proto.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = True
# Container healthchecks call the health endpoint over plain HTTP.
SECURE_REDIRECT_EXEMPT = [r"^api/v1/health/$"]
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = 31_536_000
# D-028: hard to undo, so off until the production domain is chosen (D-004).
SECURE_HSTS_INCLUDE_SUBDOMAINS = env.bool(
    "DJANGO_HSTS_INCLUDE_SUBDOMAINS", default=False
)
SECURE_HSTS_PRELOAD = env.bool("DJANGO_HSTS_PRELOAD", default=False)
