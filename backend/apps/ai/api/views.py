"""The AI settings and status API (under /api/v1/ai/; D-011, D-124)."""

from typing import Any, cast

from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.access.checks import requires
from apps.accounts.models import User
from apps.ai import service
from apps.ai.models import DEFAULT_MODEL
from apps.core import secrets

from .serializers import (
    AiSettingsSerializer,
    AiSettingsWriteSerializer,
    AiStatusSerializer,
    AiTestSerializer,
)

_MANAGE = requires("admin.settings.manage")


def _settings_body() -> dict[str, Any]:
    row = service.get_settings()
    return {
        "has_key": secrets.has_secret(service.KEY_NAME),
        "model": row.model,
        "default_model": DEFAULT_MODEL,
        "updated_at": row.updated_at,
    }


@method_decorator(never_cache, name="dispatch")
class AiStatusView(APIView):
    """Whether AI actions can be offered. Any signed-in user may ask."""

    permission_classes = [IsAuthenticated]

    @extend_schema(operation_id="aiStatus", responses={200: AiStatusSerializer})
    def get(self, request: Request) -> Response:
        return Response({"configured": service.current_status().configured})


@method_decorator(never_cache, name="dispatch")
@method_decorator(sensitive_post_parameters("api_key"), name="dispatch")
class AiSettingsView(APIView):
    permission_classes = [_MANAGE]

    @extend_schema(
        operation_id="aiSettingsRetrieve", responses={200: AiSettingsSerializer}
    )
    def get(self, request: Request) -> Response:
        return Response(AiSettingsSerializer(_settings_body()).data)

    @extend_schema(
        operation_id="aiSettingsUpdate",
        request=AiSettingsWriteSerializer,
        responses={200: AiSettingsSerializer},
    )
    def patch(self, request: Request) -> Response:
        serializer = AiSettingsWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        service.update_settings(
            cast("User", request.user),
            model=data.get("model"),
            api_key=data.get("api_key"),
            request=request,
        )
        return Response(AiSettingsSerializer(_settings_body()).data)


class AiKeyView(APIView):
    permission_classes = [_MANAGE]

    @extend_schema(operation_id="aiKeyDestroy", responses={204: None})
    def delete(self, request: Request) -> Response:
        service.delete_key(cast("User", request.user), request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class AiTestView(APIView):
    permission_classes = [_MANAGE]

    @extend_schema(
        operation_id="aiTestConnection", request=None, responses={200: AiTestSerializer}
    )
    def post(self, request: Request) -> Response:
        model = service.test_connection(cast("User", request.user), request=request)
        return Response({"model": model})
