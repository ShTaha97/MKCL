"""When a signed-in session ends (spec §3.4, D-044, D-045)."""

from django.conf import settings
from django.http import HttpRequest

from apps.accounts import clock
from apps.accounts.models import User

STARTED_AT = "mkcl_started_at"
LAST_SEEN = "mkcl_last_seen"
PASSWORD_VERSION = "mkcl_password_version"  # noqa: S105 (a session key name)

# `last_seen` is written only when it moved this much, to spare a write per request.
TOUCH_SECONDS = 60


def start(request: HttpRequest, user: User) -> None:
    """Stamps a session that has just signed in."""
    now = clock.now()
    request.session[STARTED_AT] = now
    request.session[LAST_SEEN] = now
    request.session[PASSWORD_VERSION] = user.password_version


def keep_after_password_change(request: HttpRequest, user: User) -> None:
    """Lets the session that changed the password survive the new version."""
    request.session[PASSWORD_VERSION] = user.password_version


def resume(request: HttpRequest, user: User) -> bool:
    """True, and the activity recorded, if the session may continue."""
    started_at = request.session.get(STARTED_AT)
    last_seen = request.session.get(LAST_SEEN)
    if started_at is None or last_seen is None:
        return False
    now = clock.now()
    if (
        not user.is_active
        or request.session.get(PASSWORD_VERSION) != user.password_version
        or now - last_seen > settings.MKCL_SESSION_IDLE_SECONDS
        or now - started_at > settings.MKCL_SESSION_ABSOLUTE_SECONDS
    ):
        return False
    if now - last_seen >= TOUCH_SECONDS:
        request.session[LAST_SEEN] = now
    return True
