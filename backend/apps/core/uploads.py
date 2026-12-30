"""Chunked upload (spec §5.2, D-058).

Parts arrive in order and are kept as temporary objects until the upload is
completed. The session row is locked for every change, so two simultaneous
requests cannot both append.
"""

import datetime
import hashlib
import logging
import tempfile
import uuid
from typing import IO

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import transaction
from django.http import Http404
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from rest_framework import status
from rest_framework.exceptions import APIException

from apps.accounts.models import User
from apps.core import files
from apps.core.models import StoredFile, UploadSession

logger = logging.getLogger(__name__)

# Assembled files larger than this go to a temporary file on disk.
SPOOL_BYTES = 8 * 1024 * 1024


class UploadOutOfOrder(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "upload_out_of_order"
    default_detail = _("The parts arrived in the wrong order. Upload the file again.")


class UploadPartMismatch(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "upload_part_mismatch"
    default_detail = _("A part was sent again with different content.")


class UploadPartSize(APIException):
    status_code = status.HTTP_400_BAD_REQUEST
    default_code = "upload_part_size"
    default_detail = _("The part does not have the expected size.")


class UploadExpired(APIException):
    status_code = status.HTTP_410_GONE
    default_code = "upload_expired"
    default_detail = _("Refresh the page, then upload the file again.")


class UploadIncomplete(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "upload_incomplete"
    default_detail = _(
        "The file arrived incomplete or changed during the upload. Upload it again."
    )


class TooManyUploads(APIException):
    status_code = status.HTTP_429_TOO_MANY_REQUESTS
    default_code = "too_many_uploads"
    default_detail = _("Finish or abandon your other uploads first.")


class UploadBadType(APIException):
    status_code = status.HTTP_400_BAD_REQUEST
    default_code = "upload_bad_type"
    default_detail = _("The file is not a valid image.")


def expires_at(session: UploadSession) -> datetime.datetime:
    return session.created_at + _ttl()


def start_upload(
    user: User, *, name: str, size: int, sha256: str, kind: str
) -> UploadSession:
    """The caller has validated the values. Refuses past the open-upload limit."""
    part_size: int = settings.MKCL_UPLOAD_PART_BYTES
    with transaction.atomic():
        # The user's row lock makes the count and the insert one step.
        User.objects.select_for_update().filter(pk=user.pk).exists()
        open_uploads = UploadSession.objects.filter(
            user=user, file__isnull=True, created_at__gte=timezone.now() - _ttl()
        ).count()
        if open_uploads >= settings.MKCL_UPLOAD_MAX_OPEN:
            raise TooManyUploads()
        return _create_session(user, name, size, sha256, kind, part_size)


def _create_session(
    user: User, name: str, size: int, sha256: str, kind: str, part_size: int
) -> UploadSession:
    return UploadSession.objects.create(
        user=user,
        name=name,
        size=size,
        sha256=sha256,
        kind=kind,
        part_size=part_size,
        part_count=(size + part_size - 1) // part_size,
    )


def get_session(user: User, upload_id: uuid.UUID) -> UploadSession:
    """The user's own upload; anybody else's does not exist for them."""
    try:
        return UploadSession.objects.get(pk=upload_id, user=user)
    except UploadSession.DoesNotExist:
        raise Http404 from None


def receive_part(user: User, upload_id: uuid.UUID, index: int, data: bytes) -> int:
    """Stores part `index` (0-based) and returns the number of parts received."""
    digest = hashlib.sha256(data).hexdigest()
    with transaction.atomic():
        session = _lock(user, upload_id)
        _refuse_expired(session)
        if session.received and index == session.received - 1:
            if digest != session.last_part_sha256:
                raise UploadPartMismatch()
            return session.received
        if index != session.received or index >= session.part_count:
            raise UploadOutOfOrder()
        if len(data) != _part_length(session, index):
            raise UploadPartSize()

        key = _part_key(session, index)
        # Left over if an earlier attempt failed after writing the object.
        default_storage.delete(key)
        default_storage.save(key, ContentFile(data))
        session.received += 1
        session.last_part_sha256 = digest
        session.save(update_fields=["received", "last_part_sha256"])
        return session.received


def complete_upload(user: User, upload_id: uuid.UUID) -> tuple[StoredFile, bool]:
    """Returns the file, and whether this call created it.

    A wrong size, hash or type discards the upload: the client starts again.
    """
    outcome: StoredFile | APIException
    with transaction.atomic():
        session = _lock(user, upload_id)
        if session.file is not None:
            return session.file, False
        _refuse_expired(session)
        if session.received < session.part_count:
            raise UploadIncomplete()

        part_keys = _part_keys(session)
        with tempfile.SpooledTemporaryFile(max_size=SPOOL_BYTES) as spool:
            size, sha256 = _assemble(part_keys, spool)
            spool.seek(0)
            content_type = files.detect_content_type(
                spool.read(files.HEAD_BYTES), session.kind
            )
            if size != session.size or sha256 != session.sha256:
                outcome = UploadIncomplete()
            elif content_type is None:
                outcome = _bad_type(session.kind)
            else:
                outcome = files.save_file(
                    spool,
                    name=session.name,
                    size=size,
                    sha256=sha256,
                    content_type=content_type,
                    kind=session.kind,
                    user=user,
                )
                session.file = outcome
                session.save(update_fields=["file"])
        if isinstance(outcome, APIException):
            session.delete()

    # Outside the transaction: raising inside would undo the deletion above.
    _delete_parts(part_keys)
    if isinstance(outcome, APIException):
        raise outcome
    return outcome, True


def cleanup_expired_uploads() -> int:
    """Removes unfinished uploads past their lifetime, with their parts."""
    expired = UploadSession.objects.filter(created_at__lt=timezone.now() - _ttl())
    # Finished ones only lose their bookkeeping row; the stored file stays.
    expired.filter(file__isnull=False).delete()
    expired = expired.filter(file__isnull=True)
    removed = 0
    for upload_id in list(expired.values_list("pk", flat=True)):
        with transaction.atomic():
            # Skips one that a request is working on; the next run takes it.
            session = (
                expired.select_for_update(skip_locked=True, of=("self",))
                .filter(pk=upload_id)
                .first()
            )
            if session is None:
                continue
            _delete_parts(_part_keys(session))
            session.delete()
            removed += 1
    return removed


def _ttl() -> datetime.timedelta:
    return datetime.timedelta(seconds=settings.MKCL_UPLOAD_TTL_SECONDS)


def _lock(user: User, upload_id: uuid.UUID) -> UploadSession:
    """Must run inside a transaction."""
    session = (
        UploadSession.objects.select_for_update()
        .filter(pk=upload_id, user=user)
        .first()
    )
    if session is None:
        raise Http404
    return session


def _refuse_expired(session: UploadSession) -> None:
    if session.file_id is None and timezone.now() >= expires_at(session):
        raise UploadExpired()


def _part_length(session: UploadSession, index: int) -> int:
    if index < session.part_count - 1:
        return session.part_size
    return session.size - session.part_size * (session.part_count - 1)


def _part_key(session: UploadSession, index: int) -> str:
    return f"uploads/{session.pk}/{index}"


def _part_keys(session: UploadSession) -> list[str]:
    # One beyond `received`: a failed request may have left its object behind.
    count = min(session.received + 1, session.part_count)
    return [_part_key(session, index) for index in range(count)]


def _assemble(part_keys: list[str], target: IO[bytes]) -> tuple[int, str]:
    """Writes the parts into `target`; returns the total size and SHA-256."""
    digest = hashlib.sha256()
    size = 0
    for key in part_keys:
        with default_storage.open(key, "rb") as part:
            data = part.read()
        digest.update(data)
        size += len(data)
        target.write(data)
    return size, digest.hexdigest()


def _delete_parts(part_keys: list[str]) -> None:
    """Best effort: a leftover temporary object must not fail the request."""
    # On disk the parts leave an empty folder, removed last. S3 has no folders,
    # and deleting a missing key does nothing.
    folders = sorted({key.rsplit("/", 1)[0] for key in part_keys})
    for key in [*part_keys, *folders]:
        try:
            default_storage.delete(key)
        except Exception:
            logger.exception("Could not delete upload part %s", key)


def _bad_type(kind: str) -> UploadBadType:
    if kind == "pdf":
        return UploadBadType(_("The file is not a valid PDF."))
    return UploadBadType()
