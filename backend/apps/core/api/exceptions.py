"""One error body for the whole API.

`{"code": str, "detail": str}`, plus for validation errors
`"fields": {name: [{"code": str, "message": str}]}`. Nested names are dotted.
"""

from typing import Any

from django.core.exceptions import PermissionDenied
from django.http import Http404, HttpRequest, JsonResponse
from django.utils.functional import Promise
from django.utils.translation import gettext_lazy as _
from rest_framework import exceptions, views
from rest_framework.response import Response
from rest_framework.settings import api_settings

FieldErrors = dict[str, list[dict[str, str]]]


def error_response(status: int, code: str, detail: str | Promise) -> JsonResponse:
    """Our error body outside DRF."""
    return JsonResponse({"code": code, "detail": str(detail)}, status=status)


def exception_handler(exc: Exception, context: dict[str, Any]) -> Response | None:
    """DRF's handler (status and headers such as Retry-After), with our body."""
    response = views.exception_handler(exc, context)
    if response is None:
        return None
    # DRF converts these two only inside its own handler.
    if isinstance(exc, Http404):
        exc = exceptions.NotFound()
    elif isinstance(exc, PermissionDenied):
        exc = exceptions.PermissionDenied()

    if isinstance(exc, exceptions.ValidationError):
        response.data = {
            "code": "invalid",
            "detail": str(_("Some of the submitted values are not valid.")),
            "fields": _flatten(exc.detail),
        }
    elif isinstance(exc, exceptions.APIException):
        code = getattr(exc.detail, "code", None) or exc.default_code
        detail = response.data.get("detail", exc.default_detail)
        response.data = {"code": code, "detail": str(detail)}
    return response


def csrf_failure(request: HttpRequest, reason: str = "") -> JsonResponse:
    """`CSRF_FAILURE_VIEW`. The reason is logged by Django, not sent."""
    return error_response(
        403, "csrf_failed", _("The security token is missing or out of date.")
    )


def _flatten(detail: Any, name: str = "") -> FieldErrors:
    """Turns DRF's nested error structure into one level of named lists."""
    items: list[tuple[Any, Any]] = []
    errors: list[dict[str, str]] = []
    if isinstance(detail, dict):
        items = list(detail.items())
    elif isinstance(detail, list):
        for index, item in enumerate(detail):
            if isinstance(item, (dict, list)):
                items.append((index, item))
            else:
                errors.append({"code": item.code, "message": str(item)})
    else:
        errors.append({"code": detail.code, "message": str(detail)})

    fields: FieldErrors = {}
    if errors:
        fields[name or api_settings.NON_FIELD_ERRORS_KEY] = errors
    for key, value in items:
        fields.update(_flatten(value, f"{name}.{key}" if name else str(key)))
    return fields
