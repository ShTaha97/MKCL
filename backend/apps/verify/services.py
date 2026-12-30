"""Public verification of issued documents (D-013; spec §4.3) and its photos (D-115).

`find` turns a token into what the public may see: never mobiles or ID numbers.
Barcode reports, issued soil reports and level-receipt letters carry tokens
(D-013, D-139 #5, D-143 #1). All are 80 random bits in the same format, kept on
their own records; `find` asks each kind in turn. A receipt letter has no
stored file: its page shows the letter's details only. (A shared
IssuedDocument table, token → record, is the plan of docs/architecture.md;
D-143 #7 kept extending `find` for the receipts too, so that ~7,000 barcode
tokens need no copy and no service a second write. New tokens are checked
against every table.)

Wrong codes are counted per IP address and clock hour (Riyadh), as the old
`verify_probe` did: once an address has `MKCL_VERIFY_MAX_MISSES` of them in the
current hour, every request from it is refused until the hour ends.
"""

import hashlib
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta

from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.db.models import Max
from django.http import HttpRequest
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from rest_framework.exceptions import ErrorDetail, ValidationError
from rest_framework.request import Request

from apps.accounts.models import User
from apps.barcode.models import Report, ReportStatus
from apps.core import audit
from apps.core.models import FileKind, StoredFile

from .models import ALT_MAX_LENGTH, VerifyPhoto

HttpLike = HttpRequest | Request | None

TOKEN_PATTERN = re.compile(r"^[a-f0-9]{20}\Z")
DEFAULT_MAX_MISSES = 120


# Finding a document ----------------------------------------------------------------


@dataclass(frozen=True)
class PublicDocument:
    """What the verification page shows, and the approved copy it serves."""

    number: str
    type_name: str
    project_name: str
    customer_name: str
    approved_on: date | None
    # None: nothing to download (a level-receipt letter, D-143 #1).
    file: StoredFile | None = None
    filename: str = ""
    # A trial record (D-126): the page shows a red "not official" notice.
    is_trial: bool = False
    # Further (label, value) rows, e.g. a receipt letter's location and result.
    details: tuple[tuple[str, str], ...] = ()


def find(token: str) -> PublicDocument | None:
    """The document behind a token, or None (unknown, deleted or never approved).

    The copy is the last approved one (`served_version`): while a new version
    waits for approval, the QR still opens the previous approved copy.
    """
    if not TOKEN_PATTERN.match(token):
        return None
    return _barcode(token) or _soil(token) or _receipt(token)


def _barcode(token: str) -> PublicDocument | None:
    report = (
        Report.objects.select_related(
            "type",
            "project__customer",
            "served_version__stamped",
        )
        .filter(token=token)
        .exclude(status=ReportStatus.DELETED)
        .first()
    )
    if report is None:
        return None
    version = report.served_version
    if version is None or version.is_deleted or version.stamped is None:
        return None
    approved_at = version.confirmed_at or report.confirmed_at
    project = report.project
    return PublicDocument(
        number=report.number,
        type_name=report.type.name,
        project_name=project.name if project else "",
        customer_name=project.customer.name if project else "",
        approved_on=timezone.localdate(approved_at) if approved_at else None,
        file=version.stamped,
        filename=_filename(report.number, version.original_name),
    )


SOIL_TYPE_NAME = "تقرير دراسة تربة"


def _soil(token: str) -> PublicDocument | None:
    """An issued soil report: the latest approved (stamped) copy."""
    from apps.soil.models import SoilReport

    report = (
        SoilReport.objects.select_related(
            "soil_project__customer",
            "soil_project__project",
            "served_version__stamped",
        )
        .filter(token=token, issued_at__isnull=False)
        .first()
    )
    if report is None:
        return None
    version = report.served_version
    if version is None or version.stamped is None:
        return None
    soil = report.soil_project
    approved_at = version.approved_at or report.issued_at
    return PublicDocument(
        number=soil.mg,
        type_name=SOIL_TYPE_NAME,
        project_name=soil.project.name if soil.project else "",
        customer_name=soil.customer.name,
        approved_on=timezone.localdate(approved_at) if approved_at else None,
        file=version.stamped,
        filename=f"{soil.mg}.pdf",
        is_trial=soil.is_trial,
    )


def _receipt(token: str) -> PublicDocument | None:
    """A level-receipt letter: only the clean one (approved and paid, D-015)."""
    from apps.receipts.models import Decision, LevelReceipt, State
    from apps.receipts.rules import LETTER_TITLES

    receipt = (
        LevelReceipt.objects.select_related("project")
        .filter(token=token, state=State.APPROVED)
        .first()
    )
    if receipt is None or not receipt.is_paid:
        return None
    place = (
        f"قطعة {receipt.plot_number or '—'} — مخطط {receipt.plan or '—'} — "
        f"حي {receipt.district or '—'}"
    )
    approved_at = receipt.approved_at
    return PublicDocument(
        number=receipt.letter_number,
        type_name=LETTER_TITLES[receipt.kind],
        project_name=receipt.project.name if receipt.project else "",
        customer_name=receipt.client_name,
        approved_on=timezone.localdate(approved_at) if approved_at else None,
        is_trial=receipt.is_trial,
        details=(
            ("الموقع", place),
            ("القرار", Decision(receipt.decision).label if receipt.decision else "—"),
        ),
    )


def _filename(number: str, original_name: str) -> str:
    """The old page's download name: the uploaded name, else `<number>.pdf`."""
    name = original_name or f"{number.replace('/', '-')}.pdf"
    return name if name.lower().endswith(".pdf") else f"{name}.pdf"


# Wrong codes per address and hour ----------------------------------------------------


def _miss_key(ip: str) -> str:
    hour = timezone.localtime().strftime("%Y%m%d%H")
    # Hashed, like the old `sha1(ip)`: no address is kept readably.
    digest = hashlib.sha256(ip.encode()).hexdigest()
    return f"verify:miss:{hour}:{digest}"


def _max_misses() -> int:
    return int(getattr(settings, "MKCL_VERIFY_MAX_MISSES", DEFAULT_MAX_MISSES))


def is_blocked(ip: str) -> bool:
    """Whether this address has used up its wrong codes for the current hour."""
    count: int = cache.get(_miss_key(ip), 0)
    return count >= _max_misses()


def count_miss(ip: str) -> int:
    """Counts one wrong code; returns this hour's total for the address."""
    key = _miss_key(ip)
    # The hour is in the key, so an hour and a bit is enough to keep it.
    timeout = 3600 + 60
    cache.add(key, 0, timeout=timeout)
    try:
        return int(cache.incr(key))
    except ValueError:  # expired between the two calls
        cache.add(key, 1, timeout=timeout)
        return 1


def seconds_to_next_hour() -> int:
    now = timezone.localtime()
    next_hour = now.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    return max(1, int((next_hour - now).total_seconds()))


def client_ip(request: HttpRequest | Request) -> str:
    return str(request.META.get("REMOTE_ADDR", ""))


# Photos (D-115) ---------------------------------------------------------------------


def active_photos() -> list[VerifyPhoto]:
    return list(VerifyPhoto.objects.filter(is_active=True))


def _field_error(field: str, code: str, message: object) -> ValidationError:
    return ValidationError({field: [ErrorDetail(str(message), code=code)]})


def _usable_image(actor: User, stored: StoredFile) -> None:
    """The caller's own finished image upload, not yet used by a photo."""
    used = VerifyPhoto.objects.filter(file=stored).exists()
    if stored.kind != FileKind.IMAGE or stored.created_by_id != actor.pk or used:
        message = _("Upload the image again.")
        raise _field_error("file", "file_not_usable", message)


def _clean_alt(value: str) -> str:
    return " ".join(value.split())[:ALT_MAX_LENGTH]


def _snapshot(photo: VerifyPhoto) -> dict[str, object]:
    return {
        "file": str(photo.file_id),
        "alt": photo.alt,
        "position": photo.position,
        "is_active": photo.is_active,
    }


@transaction.atomic
def add_photo(
    actor: User,
    stored: StoredFile,
    *,
    alt: str = "",
    is_active: bool = True,
    request: HttpLike = None,
) -> VerifyPhoto:
    """Adds a photo at the end of the slideshow."""
    _usable_image(actor, stored)
    last = VerifyPhoto.objects.select_for_update().aggregate(top=Max("position"))
    photo = VerifyPhoto.objects.create(
        file=stored,
        alt=_clean_alt(alt),
        is_active=is_active,
        position=(last["top"] or 0) + 1,
        created_by=actor,
    )
    audit.record(
        "verify.photo.created",
        actor=actor,
        request=request,
        target=photo,
        after=_snapshot(photo),
    )
    return photo


@transaction.atomic
def update_photo(
    actor: User,
    photo: VerifyPhoto,
    *,
    alt: str | None = None,
    is_active: bool | None = None,
    request: HttpLike = None,
) -> VerifyPhoto:
    photo = VerifyPhoto.objects.select_for_update().get(pk=photo.pk)
    before = _snapshot(photo)
    if alt is not None:
        photo.alt = _clean_alt(alt)
    if is_active is not None:
        photo.is_active = is_active
    after = _snapshot(photo)
    if after != before:
        photo.save(update_fields=["alt", "is_active"])
        audit.record(
            "verify.photo.updated",
            actor=actor,
            request=request,
            target=photo,
            before=before,
            after=after,
        )
    return photo


@transaction.atomic
def delete_photo(actor: User, photo: VerifyPhoto, *, request: HttpLike = None) -> None:
    """Removes the photo from the page. The stored file itself is kept (D-021)."""
    before = _snapshot(photo)
    audit.record(
        "verify.photo.deleted",
        actor=actor,
        request=request,
        target=photo,
        before=before,
    )
    photo.delete()


@transaction.atomic
def reorder_photos(
    actor: User, ids: Sequence[int], *, request: HttpLike = None
) -> list[VerifyPhoto]:
    """Sets the slideshow order. `ids` must name every photo exactly once."""
    photos = {p.pk: p for p in VerifyPhoto.objects.select_for_update()}
    if sorted(ids) != sorted(photos):
        message = _("List every photo exactly once.")
        raise _field_error("ids", "order_mismatch", message)
    before = [p.pk for p in sorted(photos.values(), key=lambda p: (p.position, p.pk))]
    for position, pk in enumerate(ids, start=1):
        photo = photos[pk]
        if photo.position != position:
            photo.position = position
            photo.save(update_fields=["position"])
    if list(ids) != before:
        audit.record(
            "verify.photo.reordered",
            actor=actor,
            request=request,
            before={"order": before},
            after={"order": list(ids)},
        )
    return list(VerifyPhoto.objects.all())
