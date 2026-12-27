"""P1-T06: private files are streamed through Django (D-059).

`apps.core.files.stream_file(stored, *, filename=None, inline=False)` returns a
response that streams the stored bytes with:
- Content-Type of the file, Content-Length, X-Content-Type-Options: nosniff;
- Content-Disposition attachment (or inline), with the name in RFC 6266 /
  RFC 5987 form so Arabic names survive (filename*=UTF-8''...);
- Cache-Control: private, no-store.
`apps.core.files.store_bytes(data, *, name, kind, user=None) -> StoredFile` saves
bytes directly (server-made files such as stamped PDFs), with the same type checks
(ValueError for a wrong type).
Modules wrap `stream_file` in their own permission-checked views.
"""

import hashlib
from collections.abc import Iterable
from typing import cast
from urllib.parse import quote

import pytest
from django.http import StreamingHttpResponse
from django.test import Client

from apps.core.files import store_bytes, stream_file
from apps.core.models import StoredFile

pytestmark = pytest.mark.django_db

DATA = b"%PDF-1.7\n" + b"x" * 5000


def body(response: StreamingHttpResponse) -> bytes:
    return b"".join(cast("Iterable[bytes]", response.streaming_content))


def test_store_bytes_saves_and_describes_the_file() -> None:
    stored = store_bytes(DATA, name="شهادة.pdf", kind="pdf")
    assert stored.size == len(DATA)
    assert stored.sha256 == hashlib.sha256(DATA).hexdigest()
    assert stored.content_type == "application/pdf"
    assert StoredFile.objects.filter(pk=stored.pk).exists()


def test_store_bytes_checks_the_type() -> None:
    with pytest.raises(ValueError):
        store_bytes(b"not a pdf", name="x.pdf", kind="pdf")


def test_stream_file_sends_the_bytes_with_safe_headers() -> None:
    stored = store_bytes(DATA, name="شهادة.pdf", kind="pdf")
    response = stream_file(stored)
    assert body(response) == DATA
    assert response["Content-Type"] == "application/pdf"
    assert response["Content-Length"] == str(len(DATA))
    assert response["X-Content-Type-Options"] == "nosniff"
    assert "no-store" in response["Cache-Control"]
    assert "private" in response["Cache-Control"]
    disposition = response["Content-Disposition"]
    assert disposition.startswith("attachment")
    assert f"filename*=UTF-8''{quote('شهادة.pdf')}" in disposition


def test_stream_file_inline_with_another_name() -> None:
    stored = store_bytes(DATA, name="a.pdf", kind="pdf")
    response = stream_file(stored, filename="MGFD-17956.pdf", inline=True)
    disposition = response["Content-Disposition"]
    assert disposition.startswith("inline")
    assert "MGFD-17956.pdf" in disposition


def test_the_s3_store_is_never_exposed() -> None:
    """No download URL that points at the store is ever produced (D-059)."""
    stored = store_bytes(DATA, name="a.pdf", kind="pdf")
    response = stream_file(stored)
    for header in ("Location", "Content-Location"):
        assert header not in response
    assert "s3" not in str(response.items()).lower().replace("s3:", "")


def test_no_generic_download_endpoint_exists() -> None:
    stored = store_bytes(DATA, name="a.pdf", kind="pdf")
    for url in (f"/api/v1/files/{stored.pk}/", f"/api/v1/uploads/{stored.pk}/"):
        assert Client().get(url).status_code in (403, 404, 405)
