"""Every change to the report register, with its rules (spec §4.2; P3-T01..T05).

Each action locks the report row, checks the user's flags on the locked row,
writes the history (Arabic sentences, verbatim from the old system), the audit log
and the notifications in one transaction. The view checks only that the user may
use the section and see the report.
"""

import re
from collections.abc import Iterable, Mapping
from datetime import date
from typing import Any

from django.conf import settings
from django.core.files.storage import default_storage
from django.db import IntegrityError, transaction
from django.http import HttpRequest
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from rest_framework import status
from rest_framework.exceptions import APIException, ErrorDetail, ValidationError
from rest_framework.request import Request

from apps.accounts.models import User
from apps.core import audit, files
from apps.core.models import FileKind, StoredFile
from apps.master.models import EngineeringOffice, Project
from apps.master.services import InUse
from apps.notifications.services import notify

from . import policy, stamping
from .models import (
    NUMBER_PATTERN,
    EntryKind,
    Report,
    ReportEntry,
    ReportStatus,
    ReportType,
    ReportVersion,
)

HttpLike = HttpRequest | Request | None
S = ReportStatus

DEFAULT_VERIFY_URL = "https://lab.majazalkhalig.com.sa/mkcl-lab/v.php?n="
TEXT_MAX_LENGTH = 1000
_NEXT_NUMBER = re.compile(r"^(.*?)(\d+)(\D*)$")
_CONTROL = re.compile(r"[\x00-\x1f\x7f]+")


# Errors -----------------------------------------------------------------------


class ActionDenied(APIException):
    """The report's flags do not allow this now; the code names the action."""

    status_code = status.HTTP_403_FORBIDDEN
    default_code = "action_denied"
    default_detail = _("You cannot do this with this report now.")


class VersionNotFound(APIException):
    status_code = status.HTTP_404_NOT_FOUND
    default_code = "version_not_found"
    default_detail = _("This version does not exist.")


class VersionLive(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "version_live"
    default_detail = _(
        "This is the current file or the approved copy the barcode opens now. "
        "It cannot be deleted."
    )


class StampFailed(APIException):
    status_code = status.HTTP_422_UNPROCESSABLE_ENTITY
    default_code = "stamp_failed"
    default_detail = _("The file could not be stamped.")


_STAMP_DETAILS = {
    "pdf_encrypted": _("The report is password-protected."),
    "pdf_unreadable": _("The PDF file is damaged or cannot be read."),
    "stamp_caption_invalid": _(
        "The report number has characters the stamp cannot print."
    ),
}

_DENIED_DETAILS = {
    "edit_denied": _("You cannot edit this report."),
    "people_denied": _("You cannot change the responsible employee or approver."),
    "upload_denied": _("You cannot upload a file for this report now."),
    "reupload_denied": _("You cannot upload a new version of this report now."),
    "send_denied": _("You cannot send this report."),
    "reject_denied": _("You cannot reject this report."),
    "final_denied": _("You cannot give this report final approval."),
    "restamp_denied": _("This report cannot be restamped."),
    "delete_denied": _("You cannot delete this report."),
    "version_delete_denied": _("You cannot delete versions of this report."),
}


def _deny(code: str) -> ActionDenied:
    return ActionDenied(_DENIED_DETAILS[code], code=code)


def _field_error(field: str, code: str, message: Any) -> ValidationError:
    return ValidationError({field: [ErrorDetail(str(message), code=code)]})


# Settings and small helpers ----------------------------------------------------


def verify_url(token: str) -> str:
    """The QR link (spec §4.3): `MKCL_VERIFY_URL` + token."""
    base: str = getattr(settings, "MKCL_VERIFY_URL", "") or DEFAULT_VERIFY_URL
    return f"{base}{token}"


def clean_text(value: str, max_length: int = TEXT_MAX_LENGTH) -> str:
    """Control characters become one space; trimmed and cut (old `bc_clean`)."""
    return _CONTROL.sub(" ", value).strip()[:max_length]


def _name(user: User | None) -> str:
    return user.get_full_name() if user is not None else ""


def _status_name(value: int) -> str:
    return str(S(value).label)


def _lock(report: Report) -> Report:
    return Report.objects.select_for_update().get(pk=report.pk)


def _history(report: Report, actor: User | None, action: str, text: str) -> None:
    ReportEntry.objects.create(
        report=report,
        kind=EntryKind.HISTORY,
        action=action,
        text=text,
        author=actor,
        author_label=_name(actor),
    )


def _note(report: Report, actor: User, text: str) -> ReportEntry:
    return ReportEntry.objects.create(
        report=report,
        kind=EntryKind.NOTE,
        text=text,
        author=actor,
        author_label=_name(actor),
    )


def _audit(
    verb: str,
    actor: User,
    request: HttpLike,
    report: Report,
    *,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
    meta: dict[str, Any] | None = None,
) -> None:
    audit.record(
        f"barcode.report.{verb}",
        actor=actor,
        request=request,
        target=report,
        before=before,
        after=after,
        meta={"number": report.number, **(meta or {})},
    )


def _notify(
    users: Iterable[User | None], kind: str, report: Report, actor: User | None
) -> None:
    recipients = [user for user in users if user is not None]
    if recipients:
        notify(
            recipients,
            kind,
            params={"number": report.number},
            target=report,
            actor=actor,
        )


def _save(report: Report, fields: Iterable[str]) -> None:
    report.touched = True
    report.save(update_fields=[*fields, "touched", "updated_at"])


def _set_status(report: Report, actor: User, new: int) -> None:
    """Changes the status and writes the old system's status line."""
    old = report.status
    report.status = new
    if old != new:
        _history(
            report,
            actor,
            "status",
            f"تم تغيير الحالة من {_status_name(old)} إلى {_status_name(new)}.",
        )


# Report types (D-114) -----------------------------------------------------------


_TYPE_FIELDS = ("name", "code", "is_archived")


def _clean_type(values: Mapping[str, Any]) -> dict[str, Any]:
    cleaned = dict(values)
    if "name" in cleaned:
        cleaned["name"] = clean_text(cleaned["name"], 200)
        if not cleaned["name"]:
            raise _field_error("name", "blank", _("Enter a name."))
    if "code" in cleaned:
        cleaned["code"] = clean_text(cleaned["code"], 20)
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9/._-]{0,19}", cleaned["code"]):
            message = _("Use English letters and digits, for example MGFD.")
            raise _field_error("code", "invalid_code", message)
    return cleaned


def _check_members(users: Iterable[User], field: str) -> None:
    members = set(policy.members().values_list("pk", flat=True))
    if any(user.pk not in members for user in users):
        message = _("Choose people who use the barcode section.")
        raise _field_error(field, "not_member", message)


@transaction.atomic
def create_type(
    actor: User, data: Mapping[str, Any], *, request: HttpLike = None
) -> ReportType:
    values = _clean_type(data)
    users = list(values.pop("responsible_users", []))
    _check_members(users, "responsible_users")
    report_type = ReportType.objects.create(
        **{name: values[name] for name in _TYPE_FIELDS if name in values}
    )
    report_type.responsible_users.set(users)
    audit.record(
        "barcode.type.created",
        actor=actor,
        request=request,
        target=report_type,
        after=_type_snapshot(report_type),
    )
    return report_type


@transaction.atomic
def update_type(
    actor: User,
    report_type: ReportType,
    data: Mapping[str, Any],
    *,
    request: HttpLike = None,
) -> ReportType:
    report_type = ReportType.objects.select_for_update().get(pk=report_type.pk)
    before = _type_snapshot(report_type)
    values = _clean_type(data)
    if "responsible_users" in values:
        users = list(values.pop("responsible_users"))
        _check_members(users, "responsible_users")
        report_type.responsible_users.set(users)
    for name in _TYPE_FIELDS:
        if name in values:
            setattr(report_type, name, values[name])
    report_type.save()
    after = _type_snapshot(report_type)
    if after != before:
        audit.record(
            "barcode.type.updated",
            actor=actor,
            request=request,
            target=report_type,
            before=before,
            after=after,
        )
    return report_type


@transaction.atomic
def delete_type(
    actor: User, report_type: ReportType, *, request: HttpLike = None
) -> None:
    """Only a type no report uses; otherwise archive it."""
    if Report.objects.filter(type=report_type).exists():
        raise InUse
    snapshot = _type_snapshot(report_type)
    audit.record(
        "barcode.type.deleted",
        actor=actor,
        request=request,
        target=report_type,
        before=snapshot,
    )
    report_type.delete()


def _type_snapshot(report_type: ReportType) -> dict[str, Any]:
    return {
        "name": report_type.name,
        "code": report_type.code,
        "is_archived": report_type.is_archived,
        "responsible_users": sorted(
            report_type.responsible_users.values_list("pk", flat=True)
        ),
    }


# Creating and editing ------------------------------------------------------------


def _clean_number(value: str, *, exclude: int | None = None) -> str:
    number = clean_text(value, 40)
    if not NUMBER_PATTERN.fullmatch(number):
        message = _(
            "Write the report number in English letters and digits, "
            "for example MGFD-17956."
        )
        raise _field_error("number", "invalid_number", message)
    _require_free_number(number, exclude=exclude)
    return number


def _require_free_number(number: str, *, exclude: int | None = None) -> None:
    taken = Report.objects.filter(number__iexact=number).exclude(status=S.DELETED)
    if exclude is not None:
        taken = taken.exclude(pk=exclude)
    if taken.exists():
        message = _("Report number {number} already exists.").format(number=number)
        raise _field_error("number", "number_taken", message)


def _require_active(field: str, record: Any) -> None:
    if record is not None and record.is_archived:
        message = _("This record is archived. Restore it to link it.")
        raise _field_error(field, "archived", message)


@transaction.atomic
def create_report(
    actor: User, data: Mapping[str, Any], *, request: HttpLike = None
) -> Report:
    """Spec §4.2 step 1: every new report starts in progress (1).

    Leaving "office" out takes the project's office (D-117); null means none.
    """
    report_type: ReportType = data["type"]
    project: Project = data["project"]
    office: EngineeringOffice | None = data.get("office", project.office)
    if office is not None and office.is_archived and "office" not in data:
        office = None
    responsible: User | None = data.get("responsible")
    approver: User | None = data.get("approver")
    _require_active("type", report_type)
    _require_active("project", project)
    _require_active("office", office)
    if responsible is not None:
        _check_members([responsible], "responsible")
    if approver is not None:
        _check_members([approver], "approver")
    number = _clean_number(data["number"])

    report = Report(
        number=number,
        type=report_type,
        project=project,
        office=office,
        responsible=responsible,
        approver=approver,
        created_by=actor,
        status=S.IN_PROGRESS,
        touched=True,
    )
    try:
        with transaction.atomic():
            report.save(force_insert=True)
    except IntegrityError:
        # Another request took the number after it was checked.
        _require_free_number(number)
        raise
    _history(report, actor, "created", "تم إنشاء التقرير.")
    if responsible:
        text = f"تم تعيين {_name(responsible)} كموظف مسؤول."
        _history(report, actor, "responsible", text)
    if approver:
        text = f"تم تعيين {_name(approver)} كمشرف على التقرير."
        _history(report, actor, "approver", text)
    _audit("created", actor, request, report, after=_snapshot(report))
    _notify([responsible], "barcode.report.new_for_you", report, actor)
    _notify([approver], "barcode.report.approver_assigned", report, actor)
    return report


@transaction.atomic
def update_report(
    actor: User,
    report: Report,
    data: Mapping[str, Any],
    *,
    request: HttpLike = None,
) -> Report:
    """Number, type, office and project (the `edit` flag). Only changes count.

    A new project brings its office unless "office" is given too.
    """
    report = _lock(report)
    changes: dict[str, Any] = {}
    if "number" in data and clean_text(data["number"], 40) != report.number:
        changes["number"] = data["number"]
    for name in ("type", "project", "office"):
        if name in data and data[name] != getattr(report, name):
            changes[name] = data[name]
    if not changes:
        return report
    if not policy.flags(actor, report).edit:
        raise _deny("edit_denied")
    if "number" in changes:
        changes["number"] = _clean_number(changes["number"], exclude=report.pk)
    if "project" in changes and changes["project"] is None:
        raise _field_error("project", "null", _("Choose the project."))
    for name in ("type", "project", "office"):
        if name in changes:
            _require_active(name, changes[name])
    if "project" in changes and "office" not in data:
        # The new project's office comes along, unless it is archived (D-117).
        office = changes["project"].office
        office = None if office is not None and office.is_archived else office
        if office != report.office:
            changes["office"] = office

    before = _snapshot(report)
    texts = {
        "type": "تم تغيير نوع التقرير.",
        "office": "تم تغيير المكتب الهندسي.",
        "project": "تم تغيير المشروع.",
    }
    if "number" in changes:
        text = f"تم تغيير رقم التقرير من {report.number} إلى {changes['number']}."
        _history(report, actor, "number", text)
    for name, value in changes.items():
        setattr(report, name, value)
        if name in texts:
            _history(report, actor, name, texts[name])
    try:
        with transaction.atomic():
            _save(report, changes)
    except IntegrityError:
        _require_free_number(report.number, exclude=report.pk)
        raise
    _audit("updated", actor, request, report, before=before, after=_snapshot(report))
    return report


@transaction.atomic
def change_people(
    actor: User,
    report: Report,
    data: Mapping[str, Any],
    *,
    request: HttpLike = None,
) -> Report:
    """The responsible employee and the approver (the `editppl` flag)."""
    report = _lock(report)
    changes = {
        name: data[name]
        for name in ("responsible", "approver")
        if name in data and data[name] != getattr(report, name)
    }
    if not changes:
        return report
    if not policy.flags(actor, report).editppl:
        raise _deny("people_denied")
    for name, user in changes.items():
        if user is not None:
            _check_members([user], name)

    before = _snapshot(report)
    words = {
        "responsible": ("كموظف مسؤول", "الموظف المسؤول"),
        "approver": ("كمشرف على التقرير", "مشرف التقرير"),
    }
    for name, new in changes.items():
        old: User | None = getattr(report, name)
        as_role, role = words[name]
        if new is None:
            text = f"تمت إزالة {role}."
        elif old is None:
            text = f"تم تعيين {_name(new)} {as_role}."
        else:
            text = f"تم تغيير {role} من {_name(old)} إلى {_name(new)}."
        _history(report, actor, name, text)
        setattr(report, name, new)
    _save(report, changes)
    _audit(
        "people_changed", actor, request, report, before=before, after=_snapshot(report)
    )
    if "responsible" in changes:
        kind = "barcode.report.responsible_assigned"
        _notify([changes["responsible"]], kind, report, actor)
    if "approver" in changes:
        _notify(
            [changes["approver"]], "barcode.report.approver_assigned", report, actor
        )
    return report


def _snapshot(report: Report) -> dict[str, Any]:
    return {
        "number": report.number,
        "type": report.type_id,
        "status": report.status,
        "project": report.project_id,
        "office": report.office_id,
        "responsible": report.responsible_id,
        "approver": report.approver_id,
    }


# Files ----------------------------------------------------------------------------


def _usable_upload(actor: User, stored: StoredFile) -> None:
    """The caller's own finished PDF upload, not yet part of any report."""
    used = (
        ReportVersion.objects.filter(original=stored).exists()
        or ReportVersion.objects.filter(stamped=stored).exists()
    )
    if stored.kind != FileKind.PDF or stored.created_by_id != actor.pk or used:
        message = _("Upload the PDF file again.")
        raise _field_error("file", "file_not_usable", message)


def _add_version(actor: User, report: Report, stored: StoredFile) -> ReportVersion:
    last = report.versions.order_by("-number").values_list("number", flat=True)
    return ReportVersion.objects.create(
        report=report,
        number=(last.first() or 0) + 1,
        original=stored,
        original_name=stored.name,
        uploaded_by=actor,
    )


@transaction.atomic
def upload_file(
    actor: User, report: Report, stored: StoredFile, *, request: HttpLike = None
) -> Report:
    """Spec §4.2 step 2: in 0/1/3/4 -> 3. A replaced file stays as a version."""
    report = _lock(report)
    if not policy.flags(actor, report).upload:
        raise _deny("upload_denied")
    _usable_upload(actor, stored)
    previous = report.current_version
    version = _add_version(actor, report, stored)
    if previous is None:
        _history(report, actor, "uploaded", "تم رفع ملف التقرير.")
    else:
        text = (
            f"تم حفظ النسخة السابقة رقم {previous.number} ورفع نسخة جديدة من التقرير."
        )
        _history(report, actor, "archived", text)
    report.current_version = version
    report.confirmed = False
    report.confirmed_by = None
    report.confirmed_at = None
    _set_status(report, actor, S.UPLOADED)
    _save(
        report,
        ["current_version", "status", "confirmed", "confirmed_by", "confirmed_at"],
    )
    _audit(
        "uploaded",
        actor,
        request,
        report,
        meta={"version": version.number, "file": str(stored.pk)},
    )
    _notify([report.approver], "barcode.report.needs_review", report, actor)
    return report


@transaction.atomic
def reupload_file(
    actor: User, report: Report, stored: StoredFile, *, request: HttpLike = None
) -> Report:
    """Spec §4.2 step 6: in 5/7 -> 7. The QR keeps the last approved copy."""
    report = _lock(report)
    if not policy.flags(actor, report).reup:
        raise _deny("reupload_denied")
    _usable_upload(actor, stored)
    previous = report.current_version
    if previous is None:  # the reup flag needs a file
        raise _deny("reupload_denied")
    version = _add_version(actor, report, stored)
    text = f"تم حفظ النسخة السابقة رقم {previous.number} ورفع نسخة جديدة من التقرير."
    _history(report, actor, "archived", text)
    report.current_version = version
    report.confirmed = False
    report.confirmed_by = None
    report.confirmed_at = None
    _set_status(report, actor, S.AWAITING_FINAL)
    _save(
        report,
        ["current_version", "status", "confirmed", "confirmed_by", "confirmed_at"],
    )
    _audit(
        "uploaded",
        actor,
        request,
        report,
        meta={"version": version.number, "file": str(stored.pk), "reupload": True},
    )
    _notify(policy.final_users(), "barcode.report.awaiting_final", report, actor)
    return report


# Review ---------------------------------------------------------------------------


@transaction.atomic
def send(actor: User, report: Report, *, request: HttpLike = None) -> Report:
    """Spec §4.2 step 3: 3 -> 7."""
    report = _lock(report)
    if not policy.flags(actor, report).send:
        raise _deny("send_denied")
    report.status = S.AWAITING_FINAL
    _history(report, actor, "sent", "تم إرسال التقرير للموافقة النهائية.")
    _save(report, ["status"])
    _audit("sent", actor, request, report)
    _notify(policy.final_users(), "barcode.report.awaiting_final", report, actor)
    return report


@transaction.atomic
def reject(
    actor: User, report: Report, reason: str, *, request: HttpLike = None
) -> Report:
    """Spec §4.2 step 4: 3/7 -> 4, with a reason kept as a note."""
    report = _lock(report)
    if not policy.flags(actor, report).reject:
        raise _deny("reject_denied")
    reason = clean_text(reason)
    if not reason:
        raise _field_error("reason", "reason_required", _("Write the reason."))
    report.status = S.REJECTED
    _history(report, actor, "rejected", "تم رفض التقرير.")
    _note(report, actor, f"سبب الرفض: {reason}")
    _save(report, ["status"])
    _audit("rejected", actor, request, report, meta={"reason": reason})
    _notify([report.responsible], "barcode.report.rejected", report, actor)
    return report


def _stamp(report: Report, version: ReportVersion, on: date, actor: User) -> StoredFile:
    """Stamps the version's original (never a stamped copy) and stores the result."""
    if version.original is None:
        raise StampFailed(_STAMP_DETAILS["pdf_unreadable"], code="pdf_unreadable")
    with default_storage.open(version.original.storage_key, "rb") as source:
        original = source.read()
    try:
        stamped = stamping.stamp_pdf(
            original,
            url=verify_url(report.token),
            caption=f"{report.number} {on:%Y-%m-%d}",
        )
    except stamping.StampError as error:
        raise StampFailed(_STAMP_DETAILS[error.code], code=error.code) from error
    name = f"confirmed-{report.number.replace('/', '-')}.pdf"
    return files.store_bytes(stamped, name=name, kind=FileKind.PDF, user=actor)


@transaction.atomic
def final_approve(actor: User, report: Report, *, request: HttpLike = None) -> Report:
    """Spec §4.2 step 5: 7 -> 5. The server stamps the current original (D-009)."""
    report = _lock(report)
    if not policy.flags(actor, report).final:
        raise _deny("final_denied")
    version = report.current_version
    if version is None:  # the final flag needs a file
        raise _deny("final_denied")
    now = timezone.now()
    stored = _stamp(report, version, timezone.localdate(now), actor)
    version.stamped = stored
    version.stamp_size = int(stamping.QR_SIZE)
    version.confirmed_by = actor
    version.confirmed_at = now
    version.save(
        update_fields=["stamped", "stamp_size", "confirmed_by", "confirmed_at"]
    )
    report.status = S.FINISHED
    report.confirmed = True
    report.confirmed_by = actor
    report.confirmed_at = now
    report.served_version = version
    report.restamped = True
    report.stamp_version = stamping.STAMP_VERSION
    _history(report, actor, "approved", "تمت الموافقة النهائية وإنهاء التقرير.")
    _save(
        report,
        [
            "status",
            "confirmed",
            "confirmed_by",
            "confirmed_at",
            "served_version",
            "restamped",
            "stamp_version",
        ],
    )
    _audit(
        "approved",
        actor,
        request,
        report,
        meta={"version": version.number, "stamped": str(stored.pk)},
    )
    _notify([report.responsible], "barcode.report.approved_yours", report, actor)
    if report.approver_id != report.responsible_id:
        _notify([report.approver], "barcode.report.approved", report, actor)
    return report


@transaction.atomic
def restamp(actor: User, report: Report, *, request: HttpLike = None) -> Report:
    """Spec §4.2 step 7: the approved copy gets the current stamp; status stays 5.

    The caption keeps the approval date.
    """
    report = _lock(report)
    if not policy.flags(actor, report).restamp:
        raise _deny("restamp_denied")
    version = report.served_version
    if version is None:  # the restamp flag needs it
        raise _deny("restamp_denied")
    approved_at = version.confirmed_at or report.confirmed_at or report.created_at
    stored = _stamp(report, version, timezone.localdate(approved_at), actor)
    previous = version.stamped
    if report.old and version.old_stamped is None and previous is not None:
        # The old system's copy is kept (spec `qr_old`).
        version.old_stamped = previous
    version.stamped = stored
    version.stamp_size = int(stamping.QR_SIZE)
    version.save(update_fields=["stamped", "stamp_size", "old_stamped"])
    report.restamped = True
    report.stamp_version = stamping.STAMP_VERSION
    _history(report, actor, "restamped", "تم تحديث باركود التقرير.")
    _save(report, ["restamped", "stamp_version"])
    _audit(
        "restamped",
        actor,
        request,
        report,
        before={"stamped": str(previous.pk) if previous else None},
        after={"stamped": str(stored.pk)},
    )
    return report


# Deleting and notes -------------------------------------------------------------


@transaction.atomic
def delete_report(actor: User, report: Report, *, request: HttpLike = None) -> Report:
    """Spec §4.2 step 8: -> 6. Soft: files and versions stay."""
    report = _lock(report)
    if not policy.flags(actor, report).delete:
        raise _deny("delete_denied")
    before = report.status
    report.status = S.DELETED
    _history(report, actor, "deleted", "تم حذف التقرير.")
    _save(report, ["status"])
    _audit("deleted", actor, request, report, before={"status": before})
    return report


@transaction.atomic
def delete_version(
    actor: User, report: Report, number: int, *, request: HttpLike = None
) -> Report:
    """Marks a previous version deleted. Its files are kept."""
    report = _lock(report)
    if not policy.flags(actor, report).vdel:
        raise _deny("version_delete_denied")
    version = (
        report.versions.select_for_update()
        .filter(number=number, is_deleted=False)
        .first()
    )
    if version is None:
        raise VersionNotFound
    if version.pk in {report.current_version_id, report.served_version_id}:
        raise VersionLive
    version.is_deleted = True
    version.deleted_by = actor
    version.deleted_at = timezone.now()
    version.save(update_fields=["is_deleted", "deleted_by", "deleted_at"])
    _history(report, actor, "version_deleted", f"تم حذف النسخة السابقة رقم {number}.")
    _save(report, [])
    _audit("version_deleted", actor, request, report, meta={"version": number})
    return report


@transaction.atomic
def add_note(
    actor: User, report: Report, text: str, *, request: HttpLike = None
) -> ReportEntry:
    """Spec §4.2 step 9: anyone who can see the report."""
    text = clean_text(text)
    if not text:
        raise _field_error("text", "blank", _("Write the note."))
    report = _lock(report)
    entry = _note(report, actor, text)
    _save(report, [])
    _audit("note_added", actor, request, report)
    _notify(
        [report.responsible, report.approver],
        "barcode.report.note_added",
        report,
        actor,
    )
    return entry


# Next number (spec §4.2) ------------------------------------------------------


def next_number(report_type: ReportType) -> dict[str, str]:
    """The suggested next number, and the highest number it follows."""
    numbers = (
        Report.objects.filter(type=report_type)
        .exclude(status=S.DELETED)
        .order_by("-created_at", "-pk")
        .values_list("number", flat=True)
    )
    newest = numbers.first()
    if newest is None:
        return {"next": "", "last": ""}
    match = _NEXT_NUMBER.match(newest)
    if match is None:
        return {"next": "", "last": newest}
    prefix, digits, suffix = match.groups()
    best_number, best_digits = newest, digits
    for number in numbers.filter(number__startswith=prefix):
        other = _NEXT_NUMBER.match(number)
        if other is None or other.group(1) != prefix or other.group(3) != suffix:
            continue
        if int(other.group(2)) > int(best_digits):
            best_number, best_digits = number, other.group(2)
    following = str(int(best_digits) + 1).zfill(len(best_digits))
    return {"next": f"{prefix}{following}{suffix}", "last": best_number}
