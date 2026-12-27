"""Test-only URLs: the real ones plus an ordinary protected endpoint."""

from django.urls import path
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from config.urls import urlpatterns as real_urlpatterns


class ProtectedView(APIView):
    def get(self, request: Request) -> Response:
        return Response({"ok": True})


urlpatterns = [
    *real_urlpatterns,
    path("api/v1/test-only/protected/", ProtectedView.as_view()),
]
