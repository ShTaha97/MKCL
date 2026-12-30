"""The public verification page at the address printed in every QR code.

`/mkcl-lab/v.php?n=<token>` (`MKCL_VERIFY_URL`, D-121) is answered here, by
Django, so it works the same on the Docker and the cPanel profiles and comes
before the frontend's catch-all route. The page is rendered on the server: no
JavaScript, so it opens fast on any phone that scans a code, and its CSP allows
nothing but its own style block and images. `&dl=1` streams the approved copy.
"""

import base64
import hashlib

from django.conf import settings
from django.http import HttpRequest, HttpResponse
from django.http.response import HttpResponseBase
from django.template.loader import render_to_string
from django.views.decorators.http import require_safe

from apps.core import files

from . import services
from .models import VerifyPhoto

PHOTO_SECONDS = 4
DEFAULT_ALT = "صورة من مختبر شركة مجاز الخليج"

_BASE_CSS = """
*{box-sizing:border-box}
body{margin:0;background:#f4f6fa;color:#1d2433;font-family:system-ui,-apple-system,
"Segoe UI",Tahoma,Arial,sans-serif;line-height:1.6}
main{max-width:560px;margin:24px auto;padding:24px;background:#fff;border-radius:12px;
box-shadow:0 1px 4px rgba(0,0,0,.08)}
h1{margin:0 0 16px;color:#2f5da8;font-size:1.25rem;text-align:center}
.box{padding:12px 16px;border-radius:8px;font-weight:700;margin:0 0 16px}
.ok{background:#e8f6ee;color:#17693b}
.bad{background:#fdecec;color:#a12020}
dl{display:grid;grid-template-columns:max-content 1fr;gap:8px 16px;margin:0 0 16px}
dt{color:#4a5468}
dd{margin:0;font-weight:600}
.num{direction:ltr;unicode-bidi:isolate;font-weight:700}
.slides{position:relative;aspect-ratio:16/9;overflow:hidden;border-radius:8px;
margin:0 0 16px;background:#e6e9f0}
.slides img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}
.button{display:block;text-align:center;background:#2f5da8;color:#fff;
text-decoration:none;padding:12px 16px;border-radius:8px;font-weight:700;
min-height:48px}
.button:focus-visible{outline:3px solid #1d2433;outline-offset:2px}
footer{margin-top:16px;color:#4a5468;font-size:.9rem;text-align:center}
"""


def slideshow_css(count: int) -> str:
    """A CSS-only fading slideshow for `count` photos (no script needed).

    Each photo shows for PHOTO_SECONDS in turn. With reduced motion, the first
    photo stays still.
    """
    if count <= 1:
        return ".slides img{opacity:1}"
    share = 100 / count
    fade = min(share / 4, 3)
    total = count * PHOTO_SECONDS
    rules = [
        f".slides img{{opacity:0;animation:mkclshow {total}s infinite}}",
        "@keyframes mkclshow{"
        "0%{opacity:0}"
        f"{fade:.2f}%{{opacity:1}}"
        f"{share:.2f}%{{opacity:1}}"
        f"{share + fade:.2f}%{{opacity:0}}"
        "100%{opacity:0}}",
    ]
    rules += [
        f".slides img:nth-child({index + 1})"
        f"{{animation-delay:{index * PHOTO_SECONDS}s}}"
        for index in range(1, count)
    ]
    rules.append(
        "@media (prefers-reduced-motion:reduce){.slides img{animation:none}"
        ".slides img:first-child{opacity:1}}"
    )
    return "".join(rules)


def _csp(css: str) -> str:
    digest = base64.b64encode(hashlib.sha256(css.encode()).digest()).decode()
    return (
        "default-src 'none'; img-src 'self'; "
        f"style-src 'sha256-{digest}'; base-uri 'none'; form-action 'none'; "
        "frame-ancestors 'none'"
    )


def _page(
    request: HttpRequest,
    *,
    token: str,
    status: int,
    document: services.PublicDocument | None = None,
    throttled: bool = False,
) -> HttpResponse:
    photos: list[VerifyPhoto] = [] if throttled else services.active_photos()
    css = _BASE_CSS + slideshow_css(len(photos))
    html = render_to_string(
        "verify/page.html",
        {
            "css": css,
            "token": token,
            "document": document,
            "throttled": throttled,
            "photos": [
                {
                    "url": f"/api/v1/verify/photos/{photo.pk}/image/",
                    "alt": photo.alt or DEFAULT_ALT,
                }
                for photo in photos
            ],
            "contact": getattr(settings, "MKCL_VERIFY_CONTACT", ""),
        },
        request=request,
    )
    response = HttpResponse(
        html, status=status, content_type="text/html; charset=utf-8"
    )
    response["Content-Security-Policy"] = _csp(css)
    _private(response)
    if throttled:
        response["Retry-After"] = str(services.seconds_to_next_hour())
    return response


def _private(response: HttpResponseBase) -> None:
    response["Cache-Control"] = "no-store"
    # The token is in the address: it must not leak to other sites.
    response["Referrer-Policy"] = "no-referrer"
    response["X-Robots-Tag"] = "noindex, nofollow"
    response["X-Frame-Options"] = "DENY"
    response["X-Content-Type-Options"] = "nosniff"
    response["Content-Language"] = "ar"


@require_safe
def legacy_page(request: HttpRequest) -> HttpResponseBase:
    """The old `v.php` (spec §4.3): `?n=<token>`, and `&dl=1` for the PDF."""
    token = request.GET.get("n", "").strip()
    ip = services.client_ip(request)
    if token and services.is_blocked(ip):
        return _page(request, token="", status=429, throttled=True)
    document = services.find(token) if token else None
    if document is None:
        if token:
            services.count_miss(ip)
        return _page(request, token="", status=404)
    if request.GET.get("dl") and document.file is not None:
        # No CSP here, so that the browser's PDF viewer is never blocked.
        response = files.stream_file(
            document.file, filename=document.filename, inline=True
        )
        _private(response)
        return response
    return _page(request, token=token, status=200, document=document)
