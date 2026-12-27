"""The project-wide error body (apps/core/api/exceptions.py)."""

from typing import Any

from django.core.exceptions import PermissionDenied
from django.http import Http404
from rest_framework import exceptions, serializers
from rest_framework.response import Response

from apps.core.api.exceptions import exception_handler


class _Line(serializers.Serializer[Any]):
    quantity = serializers.IntegerField()


class _Order(serializers.Serializer[Any]):
    customer = _Line()
    lines = _Line(many=True)


def handle(exc: Exception) -> Response:
    response = exception_handler(exc, {})
    assert response is not None
    return response


def test_django_404_and_403_get_codes() -> None:
    assert handle(Http404()).data["code"] == "not_found"
    assert handle(PermissionDenied()).data["code"] == "permission_denied"
    assert set(handle(Http404()).data) == {"code", "detail"}


def test_throttled_keeps_retry_after() -> None:
    response = handle(exceptions.Throttled(wait=30))
    assert response.data["code"] == "throttled"
    assert response["Retry-After"] == "30"


def test_nested_validation_errors_get_dotted_names() -> None:
    serializer = _Order(data={"customer": {}, "lines": [{"quantity": 1}, {}]})
    assert not serializer.is_valid()

    body = handle(exceptions.ValidationError(serializer.errors)).data

    assert body["code"] == "invalid"
    assert set(body["fields"]) == {"customer.quantity", "lines.1.quantity"}
    assert body["fields"]["customer.quantity"][0]["code"] == "required"


def test_errors_without_a_field_are_non_field_errors() -> None:
    body = handle(exceptions.ValidationError("Nope.", code="nope")).data
    assert body["fields"] == {
        "non_field_errors": [{"code": "nope", "message": "Nope."}]
    }


def test_other_exceptions_are_left_to_django() -> None:
    assert exception_handler(RuntimeError(), {}) is None
