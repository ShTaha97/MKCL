"""Test-only URLs for the request guards: the real ones plus a crashing view."""

from django.urls import path
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from config.urls import urlpatterns as real_urlpatterns


class CrashView(APIView):
    permission_classes = [AllowAny]

    def get(self, request: Request) -> Response:
        raise RuntimeError("secret internal detail")


class EchoView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request: Request) -> Response:
        return Response({"ok": True})


urlpatterns = [
    *real_urlpatterns,
    path("api/v1/test-only/crash/", CrashView.as_view()),
    path("api/v1/test-only/echo/", EchoView.as_view()),
]
