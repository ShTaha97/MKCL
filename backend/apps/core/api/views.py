from django.utils.cache import add_never_cache_headers
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core import health

from .serializers import HealthSerializer


class HealthView(APIView):
    """Public: used by load balancers and compose healthchecks."""

    # No authentication, so that no session lookup happens when the database is down.
    authentication_classes = []
    permission_classes = [AllowAny]

    @extend_schema(
        auth=[],
        responses={200: HealthSerializer, 503: HealthSerializer},
        summary="Dependency health",
    )
    def get(self, request: Request) -> Response:
        checks = health.run_checks()
        healthy = all(value == "ok" for value in checks.values())
        response = Response(
            {"status": "ok" if healthy else "error", "checks": checks},
            status=status.HTTP_200_OK
            if healthy
            else status.HTTP_503_SERVICE_UNAVAILABLE,
        )
        add_never_cache_headers(response)
        return response
