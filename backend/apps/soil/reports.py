"""The soil report, from writer to issued copy (P7-T03, P7-T04; D-139).

Old system: lab.js [FLOW:STAGES] 15349 (assign, upload, review, return),
finalCard 15157 and finalApprove 15281, stampCore 14926.

Only these actions move a project through stages 6-10 (D-139 #2); the
send-backs (8→7 and 9→8) also come here, so the return counter and the
reasons are kept whichever screen sends them.

The lab stamp is read from the lab settings at the moment of issue and kept on
the version (`stamp`), so a later settings change touches only later issues.
The QR carries the report's random `token` (80 bits, the barcode format), and
the public page serves the latest approved copy.
"""

import datetime
import secrets
from dataclasses import dataclass
from typing import Any

from django.core.files.storage import default_storage
from django.db import transaction
from django.db.models import QuerySet
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.access.checks import codes_for
from apps.accounts.models import User
from apps.barcode import stamping
from apps.barcode.services import StampFailed, verify_url
from apps.core import audit, files
from apps.core.models import FileKind, StoredFile
from apps.lab import labsettings
from apps.lab import services as lab

from . import describe, workflow
from .errors import (
    CalculationRequired,
    NotTheWriter,
    RecommendationsMissing,
    ReportMissing,
    ReportNotIssued,
    RockFileRequired,
    StageChanged,
    StageNotAllowed,
    TransitionInvalid,
    field_error,
)
from .models import (
    Base,
    BoreholeLog,
    LogLevel,
    PayStatus,
    ProjectLog,
    Recommendations,
    SoilProject,
    SoilReport,
    SoilReportVersion,
    Stage,
    WorkingFile,
)

WRITE = "lab.soil.write"
REVIEW = "lab.soil.review"
FINAL = "lab.final_approve"
WRITE_TASK = "soil.write"
WORKING_TASK = "soil.working_file"
WORKING_STAGE = "working"
TOKEN_BYTES = 10  # 80 bits, 20 hex characters (D-013, D-139 #5)

# The writer's checklist (RCHK, lab.js 11750), verbatim; the reviewer adds one.
WRITER_CHECKS = (
    "الشوارع",
    "رقم القطعة والمخطط وبيانات القطعة",
    "الاسم حسب الصك",
    "منسوب التأسيس",
    "التحمل",
    "صلاحية التربة للدفان",
    "اللوج والطبقات",
    "إضافة أي ملاحظات يكتبها المهندس",
    "التحقق من الصور",
)
REVIEW_CHECKS = (*WRITER_CHECKS, "الحسابات")

_STAMP_DETAILS = {
    "pdf_encrypted": _("The report is password-protected."),
    "pdf_unreadable": _("The PDF file is damaged or cannot be read."),
    "stamp_caption_invalid": _(
        "The report number has characters the stamp cannot print."
    ),
}


def _log_line(project: SoilProject, level: str, text: str) -> None:
    ProjectLog.objects.create(soil_project=project, level=level, text=text[:500])


def _name(user: User | None) -> str:
    if user is None:
        return ""
    return user.display_name or user.username


def _lock(project: SoilProject, expected: int | None = None) -> SoilProject:
    locked = (
        SoilProject.objects.select_for_update()
        .select_related("customer")
        .get(pk=project.pk)
    )
    if expected is not None and expected != locked.stage:
        raise StageChanged()
    return locked


def _require(actor: User, code: str) -> None:
    if code not in codes_for(actor):
        raise StageNotAllowed()


def _at(project: SoilProject, *stages: int) -> None:
    if project.stage not in stages:
        raise TransitionInvalid()


def new_token() -> str:
    """A fresh 80-bit token, unique among soil and barcode reports."""
    from apps.barcode.models import Report

    while True:
        token = secrets.token_hex(TOKEN_BYTES)
        taken = (
            SoilReport.objects.filter(token=token).exists()
            or Report.objects.filter(token=token).exists()
        )
        if not taken:
            return token


def report_of(project: SoilProject, *, create: bool = False) -> SoilReport | None:
    report = SoilReport.objects.select_for_update().filter(soil_project=project).first()
    if report is None and create:
        report = SoilReport.objects.create(soil_project=project, token=new_token())
    return report


def _report(project: SoilProject) -> SoilReport:
    report = report_of(project)
    if report is None:
        raise ReportMissing()
    return report


def writers() -> QuerySet[User]:
    """Active people who hold `lab.soil.write`, for «معد التقرير»."""
    from django.db.models import Q

    users = User.objects.filter(is_active=True)
    return (
        users.filter(
            Q(is_superuser=True)
            | Q(roles__permissions__code=WRITE, roles__permissions__is_active=True)
        )
        .distinct()
        .order_by("display_name", "username")
    )


def _usable_pdf(actor: User, stored: StoredFile) -> None:
    used = (
        SoilReportVersion.objects.filter(original=stored).exists()
        or SoilReportVersion.objects.filter(stamped=stored).exists()
    )
    if stored.kind != FileKind.PDF or stored.created_by_id != actor.pk or used:
        raise field_error("file", "file_not_usable", _("Upload the PDF file again."))


# The settlement gate (D-139 #2) --------------------------------------------------


def calculation_ready(project: SoilProject) -> bool:
    """At least one computed footing or an uploaded file; rock: the file."""
    recs = Recommendations.objects.filter(soil_project=project).first()
    sets = describe.owned_sets(project)
    has_file = any(s.files.all() for s in sets)
    rock = (recs is not None and recs.base == Base.ROCK) or any(
        s.kind == "rock" for s in sets
    )
    if rock:
        return has_file
    computed = any(f.settlement is not None for s in sets for f in s.footings.all())
    return computed or has_file


def _check_calculation(project: SoilProject) -> None:
    recs = Recommendations.objects.filter(soil_project=project).first()
    if recs is None:
        raise RecommendationsMissing()
    if calculation_ready(project):
        return
    sets = describe.owned_sets(project)
    if recs.base == Base.ROCK or any(s.kind == "rock" for s in sets):
        raise RockFileRequired()
    raise CalculationRequired()


# Assigning the writer (assignForm, lab.js 15421) -----------------------------------


@transaction.atomic
def assign_writer(
    actor: User,
    project: SoilProject,
    writer: User,
    due: datetime.date,
    note: str = "",
    *,
    expected: int | None = None,
    request: Any = None,
) -> SoilReport:
    """«توجيه كتابة التقرير»: 6→7, or a change of writer at 7 or 8."""
    _require(actor, REVIEW)
    project = _lock(project, expected)
    _at(project, Stage.LOG_REVIEW, Stage.WRITING, Stage.REPORT_REVIEW)
    if not writers().filter(pk=writer.pk).exists():
        raise field_error("writer", "invalid_writer", _("Choose a report writer."))
    _check_calculation(project)
    report = report_of(project, create=True)
    assert report is not None  # noqa: S101
    before = report.writer
    report.writer = writer
    report.due = due
    report.note = note.strip()[:300]
    report.assigned_at = timezone.now()
    report.assigned_by = actor
    report.save()
    lab.close_tasks_for(project, WRITE_TASK)
    who = _name(actor)
    if project.stage == Stage.LOG_REVIEW:
        project = workflow.move(
            actor, project, Stage.WRITING, system=True, request=request
        )
        text = f"راجع {who} الحسابات واللوج، ووجّه كتابة التقرير لـ {_name(writer)}"
    else:
        text = f"غيّر {who} معد التقرير إلى {_name(writer)}"
    _log_line(project, LogLevel.OK, f"{text} (الموعد {due.isoformat()})")
    if project.stage == Stage.WRITING:
        _writer_task(project, report, f"اكتب تقرير {project.mg}", actor, due)
    audit.record(
        "soil.report.assigned",
        actor=actor,
        request=request,
        target=project,
        before={"writer": before.pk if before else None},
        after={"writer": writer.pk, "due": due.isoformat()},
    )
    return report


def _writer_task(
    project: SoilProject,
    report: SoilReport,
    head: str,
    actor: User,
    due: datetime.date | None = None,
) -> None:
    if report.writer is None:
        return
    note = f" — {report.note}" if report.note else ""
    lab.open_task(
        WRITE_TASK,
        f"{head} — {project.customer.name}{note}"[:500],
        assignee=report.writer,
        link=project,
        stage=WRITE_TASK,
        due=due or timezone.localdate(),
        from_user=actor,
    )


# Uploading (bindFlow, lab.js 15475) -------------------------------------------------


@transaction.atomic
def upload(
    actor: User,
    project: SoilProject,
    stored: StoredFile,
    checks: list[bool],
    *,
    expected: int | None = None,
    request: Any = None,
) -> SoilReportVersion:
    """The writer's PDF, with the 9 checks ticked: 7→8."""
    _require(actor, WRITE)
    project = _lock(project, expected)
    _at(project, Stage.WRITING)
    report = _report(project)
    if report.writer_id != actor.pk and not lab.is_manager(actor):
        raise NotTheWriter()
    describe.require_checks(checks, len(WRITER_CHECKS))
    _usable_pdf(actor, stored)
    version = _add_version(report, stored, actor)
    version.writer_checks = list(WRITER_CHECKS)
    version.save(update_fields=["writer_checks"])
    report.current_version = version
    report.return_note = ""
    report.save(update_fields=["current_version", "return_note"])
    lab.close_tasks_for(project, WRITE_TASK)
    workflow.move(actor, project, Stage.REPORT_REVIEW, system=True, request=request)
    who = _name(actor)
    _log_line(
        project,
        LogLevel.OK,
        f"{who} أكمل قائمة تحقق معد التقرير ({len(WRITER_CHECKS)} بنود)",
    )
    _log_line(project, LogLevel.OK, f"رفع {who} التقرير PDF: {stored.name}")
    audit.record(
        "soil.report.uploaded",
        actor=actor,
        request=request,
        target=project,
        meta={"version": version.number, "file": str(stored.pk)},
    )
    return version


def _add_version(
    report: SoilReport,
    stored: StoredFile,
    actor: User,
    *,
    correction: str = "",
) -> SoilReportVersion:
    last = report.versions.order_by("-number").values_list("number", flat=True)
    return SoilReportVersion.objects.create(
        report=report,
        number=(last.first() or 0) + 1,
        original=stored,
        original_name=stored.name,
        uploaded_by=actor,
        is_correction=bool(correction),
        correction_reason=correction[:300],
    )


# Review (repOk 15558, repBack 15602) --------------------------------------------------


def _working_key(project: SoilProject) -> str:
    return f"soil:working:{project.pk}"


@transaction.atomic
def review_approve(
    actor: User,
    project: SoilProject,
    checks: list[bool],
    *,
    expected: int | None = None,
    request: Any = None,
) -> SoilReport:
    """The reviewer's 10 checks: 8→9. The first approval asks the writer for
    the working file (a task and an alert, red after 24 h; not blocking)."""
    _require(actor, REVIEW)
    project = _lock(project, expected)
    _at(project, Stage.REPORT_REVIEW)
    report = _report(project)
    version = report.current_version
    if version is None:
        raise ReportMissing()
    describe.require_checks(checks, len(REVIEW_CHECKS))
    version.review_checks = list(REVIEW_CHECKS)
    version.save(update_fields=["review_checks"])
    first = report.reviewed_at is None
    report.reviewed_at = timezone.now()
    report.reviewed_by = actor
    report.final_reject_reason = ""
    report.save(update_fields=["reviewed_at", "reviewed_by", "final_reject_reason"])
    workflow.move(actor, project, Stage.FINAL_APPROVAL, system=True, request=request)
    who = _name(actor)
    _log_line(
        project,
        LogLevel.OK,
        f"{who} أكمل قائمة تحقق مشيّك التقرير ({len(REVIEW_CHECKS)} بنود)",
    )
    _log_line(project, LogLevel.OK, f"راجع {who} التقرير واعتمده")
    if first and not report.working_files.exists():
        _ask_working_file(project, report, actor)
    audit.record(
        "soil.report.reviewed",
        actor=actor,
        request=request,
        target=project,
        meta={"version": version.number, "first": first},
    )
    return report


def _ask_working_file(project: SoilProject, report: SoilReport, actor: User) -> None:
    report.working_since = timezone.now()
    report.save(update_fields=["working_since"])
    writer = report.writer
    owner: dict[str, Any] = {"assignee": writer} if writer else {"audience": WRITE}
    lab.open_task(
        WORKING_TASK,
        f"ارفع ملف العمل — {project.mg} (التقرير معتمد)",
        link=project,
        stage=WORKING_STAGE,
        due=timezone.localdate(),
        from_user=actor,
        **owner,
    )
    lab.raise_alert(
        "soil",
        "warn",
        f"ملف العمل لم يرفع — {project.mg} — {_name(writer)} — "
        f"التقرير اعتمده {_name(actor)}"[:500],
        key=_working_key(project),
        record=project,
        recipients=[writer] if writer else [],
    )
    _log_line(project, LogLevel.WARN, f"بانتظار {_name(writer)}: رفع ملف العمل")


@transaction.atomic
def return_to_writer(
    actor: User,
    project: SoilProject,
    note: str,
    *,
    expected: int | None = None,
    request: Any = None,
) -> SoilReport:
    """«أعد التقرير»: 8→7 with the notes; the return counter goes up."""
    _require(actor, REVIEW)
    project = _lock(project, expected)
    _at(project, Stage.REPORT_REVIEW)
    note = note.strip()
    if not note:
        raise field_error("note", "required", _("Give the reason for sending it back."))
    report = _report(project)
    report.returns += 1
    report.return_note = note[:500]
    report.save(update_fields=["returns", "return_note"])
    workflow.move(
        actor, project, Stage.WRITING, note=note, system=True, request=request
    )
    _writer_task(project, report, f"عدّل تقرير {project.mg}: {note}", actor)
    _log_line(
        project,
        LogLevel.WARN,
        f"أعاد {_name(actor)} التقرير لـ {_name(report.writer)}: {note}",
    )
    audit.record(
        "soil.report.returned",
        actor=actor,
        request=request,
        target=project,
        meta={"note": note, "returns": report.returns},
    )
    return report


# The working file (wfUploaded, lab.js 15465) ------------------------------------------


@transaction.atomic
def add_working_file(
    actor: User, project: SoilProject, stored: StoredFile, *, request: Any = None
) -> WorkingFile:
    if not ({WRITE, REVIEW} & codes_for(actor)):
        raise StageNotAllowed()
    project = _lock(project)
    report = _report(project)
    if (
        stored.created_by_id != actor.pk
        or WorkingFile.objects.filter(file=stored).exists()
    ):
        raise field_error("file", "file_not_usable", _("Upload the file again."))
    row = WorkingFile.objects.create(
        report=report, file=stored, name=stored.name, uploaded_by=actor
    )
    if report.working_since is not None and report.working_done_at is None:
        report.working_done_at = timezone.now()
        report.save(update_fields=["working_done_at"])
        lab.close_tasks_for(project, WORKING_STAGE)
        lab.resolve_alerts(_working_key(project))
        _log_line(project, LogLevel.OK, "تم رفع ملف العمل وإغلاق التنبيه")
    audit.record(
        "soil.report.working_file",
        actor=actor,
        request=request,
        target=project,
        meta={"file": str(stored.pk)},
    )
    return row


# Stamping (stampCore, lab.js 14926; D-139 #3, #4) -------------------------------------


@dataclass(frozen=True)
class StampSettings:
    size: int
    corner: str
    pages: str
    margin: int

    @classmethod
    def current(cls) -> "StampSettings":
        return cls(
            size=int(labsettings.value("stamp.size_pt")),
            corner=str(labsettings.value("stamp.position")),
            pages=str(labsettings.value("stamp.pages")),
            margin=int(labsettings.value("stamp.margin_pt")),
        )


def caption(project: SoilProject, on: datetime.date) -> str:
    """`[TRIAL ]MG-n YYYY-MM-DD`."""
    head = "TRIAL " if project.is_trial else ""
    return f"{head}{project.mg} {on:%Y-%m-%d}"


def _stamp(
    project: SoilProject,
    report: SoilReport,
    version: SoilReportVersion,
    on: datetime.date,
    actor: User,
) -> None:
    settings = StampSettings.current()
    text = caption(project, on)
    with default_storage.open(version.original.storage_key, "rb") as source:
        original = source.read()
    try:
        stamped = stamping.stamp_pdf(
            original,
            url=verify_url(report.token),
            caption=text,
            size=settings.size,
            corner=settings.corner,
            pages=settings.pages,
            margin=settings.margin,
        )
    except stamping.StampError as error:
        raise StampFailed(_STAMP_DETAILS[error.code], code=error.code) from error
    stored = files.store_bytes(
        stamped,
        name=f"{project.mg}-v{version.number}.pdf",
        kind=FileKind.PDF,
        user=actor,
    )
    version.stamped = stored
    version.stamp = {
        "size": settings.size,
        "corner": settings.corner,
        "pages": settings.pages,
        "margin": settings.margin,
        "caption": text,
        "version": stamping.STAMP_VERSION,
    }
    version.approved_at = timezone.now()
    version.approved_by = actor
    version.save(update_fields=["stamped", "stamp", "approved_at", "approved_by"])
    report.served_version = version
    report.save(update_fields=["served_version"])


# Final approval (finalApprove 15281, finalReject 15312) -------------------------------


def is_paid(project: SoilProject) -> bool:
    return project.pay_status == PayStatus.PAID


@transaction.atomic
def final_approve(
    actor: User,
    project: SoilProject,
    reason: str = "",
    *,
    expected: int | None = None,
    request: Any = None,
) -> SoilReport:
    """«اعتماد وإصدار بالباركود»: 9→10. Freezes the summary and stamps the
    current version. Before payment it needs a written, recorded reason."""
    _require(actor, FINAL)
    project = _lock(project, expected)
    _at(project, Stage.FINAL_APPROVAL)
    report = _report(project)
    version = report.current_version
    if version is None:
        raise ReportMissing()
    reason = reason.strip()
    if not is_paid(project) and not reason:
        raise field_error(
            "reason",
            "payment_reason_required",
            _("Write why the report is approved before payment."),
        )
    now = timezone.now()
    _stamp(project, report, version, timezone.localdate(now), actor)
    report.issued_at = now
    report.issued_by = actor
    report.unpaid_reason = "" if is_paid(project) else reason[:300]
    report.final_reject_reason = ""
    report.save(
        update_fields=["issued_at", "issued_by", "unpaid_reason", "final_reject_reason"]
    )
    recs = Recommendations.objects.filter(soil_project=project).first()
    if recs is not None and recs.frozen_at is None:
        describe.freeze(recs)
    workflow.move(actor, project, Stage.DELIVERY, system=True, request=request)
    unpaid = f" (قبل السداد: {reason})" if report.unpaid_reason else ""
    _log_line(
        project, LogLevel.OK, f"اعتمد {_name(actor)} المعاملة اعتماد نهائي{unpaid}"
    )
    _log_line(project, LogLevel.OK, "صدر التقرير بالباركود")
    audit.record(
        "soil.report.issued",
        actor=actor,
        request=request,
        target=project,
        meta={
            "version": version.number,
            "stamped": str(version.stamped_id),
            "unpaid_reason": report.unpaid_reason,
            "stamp": version.stamp,
        },
    )
    return report


@transaction.atomic
def final_reject(
    actor: User,
    project: SoilProject,
    reason: str,
    *,
    expected: int | None = None,
    request: Any = None,
) -> SoilReport:
    """«لا أعتمد»: 9→8 with the reason, back to the reviewer."""
    _require(actor, FINAL)
    project = _lock(project, expected)
    _at(project, Stage.FINAL_APPROVAL)
    reason = reason.strip()
    if not reason:
        raise field_error("reason", "required", _("Give the reason."))
    report = _report(project)
    report.final_rejected_at = timezone.now()
    report.final_reject_reason = reason[:500]
    report.save(update_fields=["final_rejected_at", "final_reject_reason"])
    workflow.move(
        actor, project, Stage.REPORT_REVIEW, note=reason, system=True, request=request
    )
    _log_line(project, LogLevel.WARN, f"{_name(actor)} لم يعتمد المعاملة: {reason}")
    audit.record(
        "soil.report.final_rejected",
        actor=actor,
        request=request,
        target=project,
        meta={"reason": reason},
    )
    return report


@transaction.atomic
def issue_correction(
    actor: User,
    project: SoilProject,
    stored: StoredFile,
    reason: str,
    *,
    request: Any = None,
) -> SoilReportVersion:
    """A corrected copy after issue (D-139 #5): stamped with the same token;
    the QR then opens it. Stamped with the lab settings of today."""
    _require(actor, FINAL)
    project = _lock(project)
    report = _report(project)
    if report.issued_at is None or project.stage != Stage.DELIVERY:
        raise ReportNotIssued()
    reason = reason.strip()
    if not reason:
        raise field_error(
            "reason", "required", _("Give the reason for the correction.")
        )
    _usable_pdf(actor, stored)
    version = _add_version(report, stored, actor, correction=reason)
    _stamp(project, report, version, timezone.localdate(), actor)
    report.current_version = version
    report.save(update_fields=["current_version"])
    _log_line(
        project,
        LogLevel.WARN,
        f"أصدر {_name(actor)} نسخة مصححة رقم {version.number}: {reason}",
    )
    audit.record(
        "soil.report.corrected",
        actor=actor,
        request=request,
        target=project,
        meta={"version": version.number, "reason": reason, "stamp": version.stamp},
    )
    return version


# The final-approval cards (finalCard, lab.js 15157) -----------------------------------


def site_date(project: SoilProject) -> datetime.date | None:
    log = BoreholeLog.objects.filter(soil_project=project).first()
    return timezone.localdate(log.arrived_at) if log else None


def card(project: SoilProject) -> dict[str, Any]:
    """What the final approver sees for one project."""
    report = SoilReport.objects.filter(soil_project=project).first()
    version = report.current_version if report else None
    uploaded = version.uploaded_at if version else None
    assigned = report.assigned_at if report else None
    writing = (
        uploaded - assigned
        if uploaded is not None and assigned is not None and uploaded >= assigned
        else None
    )
    late = None
    if report is not None and report.due is not None and uploaded is not None:
        late = timezone.localdate(uploaded) > report.due
    site = site_date(project)
    return {
        "project": project,
        "report": report,
        "writer_name": _name(report.writer) if report else "",
        "due": report.due if report else None,
        "writing_seconds": int(writing.total_seconds()) if writing else None,
        "late": late,
        "returns": report.returns if report else 0,
        "site_date": site,
        "days_to_site": (site - project.opened_on).days if site else None,
        "paid": is_paid(project),
        "state": _state(project, report),
    }


def _state(project: SoilProject, report: SoilReport | None) -> str:
    if report is not None and report.issued_at is not None:
        return "issued"
    if project.stage == Stage.FINAL_APPROVAL:
        return "wait"
    return "rejected"


def queue(state: str) -> QuerySet[SoilProject]:
    """wait: at final approval; rejected: sent back by it, not yet back;
    issued: issued reports, newest first."""
    projects = SoilProject.objects.select_related("customer", "office")
    if state == "issued":
        return projects.filter(report__issued_at__isnull=False).order_by(
            "-report__issued_at"
        )
    if state == "rejected":
        return projects.filter(
            stage__in=(Stage.REPORT_REVIEW, Stage.WRITING),
            report__final_rejected_at__isnull=False,
            report__issued_at__isnull=True,
        ).order_by("-report__final_rejected_at")
    return projects.filter(stage=Stage.FINAL_APPROVAL).order_by("updated_at")
