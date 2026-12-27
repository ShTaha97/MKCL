"""Guards in front of everything under /api/ (spec §2.4; D-060, D-061, D-062)."""

from collections.abc import Callable

from django.conf import settings
from django.http import HttpRequest, HttpResponse
from django.utils.cache import patch_cache_control
from django.utils.translation import gettext_lazy as _
from rest_framework.response import Response

from apps.core.api.exceptions import error_response

UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
SAME_ORIGIN_FETCH_SITES = frozenset({"same-origin", "none"})
API_CSP = "default-src 'none'; frame-ancestors 'none'"


class RequestGuardMiddleware:
    """Must come before sessions, CSRF and authentication.

    `X-Content-Type-Options` and `Referrer-Policy` come from `SecurityMiddleware`,
    which therefore stays outside this one.
    """

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        if not request.path_info.startswith("/api/"):
            return self.get_response(request)

        response = self._refusal(request)
        if response is None:
            response = _as_envelope(self.get_response(request))
        _add_headers(response)
        return response

    def _refusal(self, request: HttpRequest) -> HttpResponse | None:
        """Decided from the headers alone: the body is never read here."""
        # Django reads no more than Content-Length bytes, and none without it.
        try:
            length = int(request.META.get("CONTENT_LENGTH") or 0)
        except ValueError:
            length = 0
        if length > settings.MKCL_MAX_BODY_BYTES:
            return error_response(
                413, "request_too_large", _("The request is too large.")
            )
        if request.method in UNSAFE_METHODS and not _is_from_our_pages(request):
            return error_response(403, "request_refused", _("Request refused."))
        return None


def _is_from_our_pages(request: HttpRequest) -> bool:
    headers = request.headers
    if headers.get("X-MKCL") != "1":
        return False
    site = headers.get("Sec-Fetch-Site")
    if site is not None and site not in SAME_ORIGIN_FETCH_SITES:
        return False
    origin = headers.get("Origin")
    return origin is None or origin == f"{request.scheme}://{request.get_host()}"


def _as_envelope(response: HttpResponse) -> HttpResponse:
    """Replaces Django's own 404 and 500 pages; responses from DRF views stay.

    Done here, not with `handler404`/`handler500`, to also cover errors raised by
    middleware and Django's debug pages. An unhandled exception has already been
    logged with its traceback (`django.request`) when its 500 arrives here; the
    body below says nothing about the cause.
    """
    if isinstance(response, Response):
        return response
    if response.get("Content-Type", "").startswith("application/json"):
        return response
    if response.status_code == 404:
        return error_response(404, "not_found", _("Not found."))
    if response.status_code == 500:
        return error_response(
            500, "server_error", _("Something went wrong on the server.")
        )
    return response


def _add_headers(response: HttpResponse) -> None:
    # Adds to what a view set, such as `private` on file downloads.
    patch_cache_control(response, no_store=True)
    response["X-Robots-Tag"] = "noindex"
    response["X-Frame-Options"] = "DENY"
    # The development-only HTML pages (API docs, browsable API) need their scripts.
    if settings.DEBUG and response.get("Content-Type", "").startswith("text/html"):
        return
    response["Content-Security-Policy"] = API_CSP
