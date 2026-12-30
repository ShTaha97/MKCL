"""Serves the built React app where no web server does it (cPanel, D-108)."""

from pathlib import Path

from django.conf import settings
from django.http import HttpRequest, HttpResponse
from django.urls import URLPattern, re_path
from django.views.decorators.http import require_safe


@require_safe
def index(request: HttpRequest) -> HttpResponse:
    """`index.html` for every page address; React Router does the rest."""
    page = Path(settings.MKCL_FRONTEND_DIR) / "index.html"
    if not page.is_file():
        return HttpResponse(
            "The frontend has not been uploaded yet.",
            status=503,
            content_type="text/plain; charset=utf-8",
        )
    response = HttpResponse(page.read_bytes(), content_type="text/html; charset=utf-8")
    # Names the current build's assets, so it is always asked for again.
    response["Cache-Control"] = "no-cache"
    return response


# Last in the list. API, static and asset addresses keep their own 404.
urlpatterns: list[URLPattern] = [
    re_path(r"^(?!(?:api|static|assets)(?:/|$))", index, name="spa"),
]
