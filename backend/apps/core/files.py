"""Private files in the default storage: S3, or a folder on cPanel (D-021, D-058,
D-059, D-112).

There is no generic download endpoint: a module wraps `stream_file` in its own
view, after checking that the user may read that file.
"""

import hashlib
import unicodedata
import uuid
from typing import IO
from urllib.parse import quote

from django.core.files import File
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.http import FileResponse
from django.utils import timezone

from apps.accounts.models import User
from apps.core.models import FileKind, StoredFile

NAME_MAX_LENGTH = 255
# How far into a file its type marker may sit (spec §5.2 for PDFs).
HEAD_BYTES = 1024
XLSX_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def clean_name(name: str) -> str:
    """The file name without path parts or control characters, at most 255 long.

    May return "" when nothing usable is left.
    """
    last = name.replace("\\", "/").rsplit("/", 1)[-1]
    kept = "".join(
        char for char in last if unicodedata.category(char) not in {"Cc", "Cf", "Cs"}
    ).strip()
    if kept in {".", ".."}:
        return ""
    if len(kept) <= NAME_MAX_LENGTH:
        return kept
    stem, dot, suffix = kept.rpartition(".")
    if dot and len(suffix) <= 16:
        return f"{stem[: NAME_MAX_LENGTH - len(suffix) - 1]}.{suffix}"
    return kept[:NAME_MAX_LENGTH]


def detect_content_type(head: bytes, kind: str) -> str | None:
    """The real type of a file from its first bytes, or None if it is not `kind`."""
    if kind == FileKind.PDF:
        return "application/pdf" if b"%PDF-" in head[:HEAD_BYTES] else None
    if kind == FileKind.IMAGE:
        if head.startswith(b"\x89PNG\r\n\x1a\n"):
            return "image/png"
        if head.startswith(b"\xff\xd8\xff"):
            return "image/jpeg"
        if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
            return "image/webp"
    if kind == FileKind.SHEET:
        # An .xlsx file is a ZIP package.
        return XLSX_CONTENT_TYPE if head.startswith(b"PK\x03\x04") else None
    return None


def save_file(
    content: IO[bytes],
    *,
    name: str,
    size: int,
    sha256: str,
    content_type: str,
    kind: str,
    user: User | None,
) -> StoredFile:
    """Stores already checked content. The object is put in place before its row."""
    file_id = uuid.uuid4()
    now = timezone.localtime()
    content.seek(0)
    key = default_storage.save(f"files/{now:%Y/%m}/{file_id}", File(content))
    try:
        return StoredFile.objects.create(
            id=file_id,
            storage_key=key,
            name=clean_name(name) or "file",
            size=size,
            sha256=sha256,
            content_type=content_type,
            kind=kind,
            created_by=user,
        )
    except Exception:
        default_storage.delete(key)
        raise


def store_bytes(
    data: bytes, *, name: str, kind: str, user: User | None = None
) -> StoredFile:
    """Saves a server-made file. Raises ValueError if the bytes are not `kind`."""
    content_type = detect_content_type(data[:HEAD_BYTES], kind)
    if content_type is None:
        raise ValueError(f"The content is not a valid {kind} file.")
    return save_file(
        ContentFile(data),
        name=name,
        size=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        content_type=content_type,
        kind=kind,
        user=user,
    )


def stream_file(
    stored: StoredFile, *, filename: str | None = None, inline: bool = False
) -> FileResponse:
    """Streams a file through Django. The caller has checked the permission."""
    response = FileResponse(
        default_storage.open(stored.storage_key, "rb"),
        content_type=stored.content_type,
    )
    response["Content-Length"] = str(stored.size)
    response["Content-Disposition"] = _disposition(
        clean_name(filename or stored.name) or "file", inline
    )
    response["X-Content-Type-Options"] = "nosniff"
    response["Cache-Control"] = "private, no-store"
    return response


def _disposition(name: str, inline: bool) -> str:
    """RFC 6266: an ASCII fallback plus the exact name in RFC 5987 form."""
    fallback = "".join(
        char if char.isascii() and char not in '"\\' else "_" for char in name
    )
    kind = "inline" if inline else "attachment"
    return f"{kind}; filename=\"{fallback}\"; filename*=UTF-8''{quote(name, safe='')}"
