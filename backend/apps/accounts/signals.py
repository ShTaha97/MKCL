from typing import Any

from django.contrib.auth.signals import user_logged_in
from django.dispatch import receiver
from django.http import HttpRequest

from apps.accounts import sessions
from apps.accounts.models import User


@receiver(user_logged_in, dispatch_uid="mkcl_start_session")
def start_session(
    sender: type[User], request: HttpRequest, user: User, **kwargs: Any
) -> None:
    """Every sign-in, however it happens, gets the session limits."""
    sessions.start(request, user)
