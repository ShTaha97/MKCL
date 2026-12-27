"""Session limits and the forced change of a temporary password."""

from collections.abc import Callable

from django.contrib.auth import SESSION_KEY, logout
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.urls import reverse
from django.utils.translation import gettext_lazy as _

from apps.accounts import sessions

# Public and must answer when the database is down, so no session lookup here.
HEALTH_URL_NAME = "health"
# What a user with a temporary password may still call.
ALLOWED_WITH_TEMPORARY_PASSWORD = (
    "auth:csrf",
    "auth:login",
    "auth:me",
    "auth:logout",
    "auth:password",
)


class SessionPolicyMiddleware:
    """Must come after `AuthenticationMiddleware`."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        if request.path == reverse(HEALTH_URL_NAME):
            return self.get_response(request)

        if request.user.is_authenticated:
            user = request.user
            if not sessions.resume(request, user):
                logout(request)
            elif user.must_change_password and self._is_gated(request):
                return JsonResponse(
                    {
                        "code": "password_change_required",
                        "detail": str(_("Change your temporary password first.")),
                    },
                    status=403,
                )
        elif SESSION_KEY in request.session:
            # Django treats a disabled account as anonymous but keeps the session,
            # which would come back to life if the account were enabled again.
            request.session.flush()
        return self.get_response(request)

    def _is_gated(self, request: HttpRequest) -> bool:
        return request.path_info.startswith("/api/") and request.path not in {
            reverse(name) for name in ALLOWED_WITH_TEMPORARY_PASSWORD
        }
