"""Test-only URLs: the real ones plus an endpoint guarded by `requires`."""

from django.urls import path
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.access.checks import requires
from config.urls import urlpatterns as real_urlpatterns


class NeedsFinalApprove(APIView):
    permission_classes = [requires("barcode.report.final_approve")]

    def get(self, request: Request) -> Response:
        return Response({"ok": True})


urlpatterns = [
    *real_urlpatterns,
    path("api/v1/test-only/needs-final-approve/", NeedsFinalApprove.as_view()),
]
