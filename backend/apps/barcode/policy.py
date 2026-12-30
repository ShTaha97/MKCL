"""Who may see and do what with a report (spec §4.2 flags; P3-T02).

The old roles map onto permission codes (docs/permissions.md):
- manager (`bc_mgr`, roles 0/2/5)      -> barcode.report.manage
- sees all (`bc_sees_all`)             -> barcode.report.view_all
- final (`bc_final_ok`)                -> barcode.report.final_approve
- full (`bc_full`), split by duty      -> barcode.report.edit_people,
  barcode.report.replace_file, barcode.report.delete, barcode.report.view_versions
- restamp                              -> barcode.report.restamp
- admins only see deleted reports      -> barcode.report.view_deleted
Superusers hold every code (D-048).
"""

from dataclasses import asdict, dataclass

from django.db.models import Q, QuerySet

from apps.access.checks import codes_for
from apps.accounts.models import User

from .models import Report, ReportStatus

S = ReportStatus
EDITABLE_BY_CREATOR = frozenset({S.NEW, S.IN_PROGRESS})
UPLOADABLE = frozenset({S.NEW, S.IN_PROGRESS, S.UPLOADED, S.REJECTED})
REUPLOADABLE = frozenset({S.FINISHED, S.AWAITING_FINAL})
MY_TASK_STATUSES = frozenset({S.NEW, S.IN_PROGRESS, S.REJECTED})


@dataclass(frozen=True)
class Flags:
    """What the user may do with the report now. Sent with every report."""

    edit: bool
    editppl: bool
    upload: bool
    send: bool
    reject: bool
    final: bool
    reup: bool
    restamp: bool
    delete: bool
    vdel: bool
    versions: bool
    note: bool

    def as_dict(self) -> dict[str, bool]:
        return asdict(self)


def has(user: User, code: str) -> bool:
    return code in codes_for(user)


def flags(user: User, report: Report) -> Flags:
    codes = codes_for(user)
    status = report.status
    is_creator = report.created_by_id is not None and report.created_by_id == user.pk
    responsible = report.responsible_id is not None and report.responsible_id == user.pk
    approver = report.approver_id is not None and report.approver_id == user.pk
    has_file = report.current_version_id is not None
    final_user = "barcode.report.final_approve" in codes
    full_files = "barcode.report.replace_file" in codes
    editor = "barcode.report.manage" in codes or (
        is_creator and status in EDITABLE_BY_CREATOR
    )
    alive = status != S.DELETED
    return Flags(
        edit=editor and status not in {S.FINISHED, S.DELETED},
        editppl=alive
        and ("barcode.report.edit_people" in codes or is_creator or responsible),
        upload=status in UPLOADABLE and (responsible or (has_file and full_files)),
        send=status == S.UPLOADED and (approver or final_user),
        reject=status in {S.UPLOADED, S.AWAITING_FINAL} and (approver or final_user),
        final=status == S.AWAITING_FINAL and final_user and has_file,
        reup=status in REUPLOADABLE and has_file and (responsible or full_files),
        restamp=status == S.FINISHED
        and report.confirmed
        and report.served_version_id is not None
        and "barcode.report.restamp" in codes,
        delete=alive and "barcode.report.delete" in codes,
        vdel=alive and "barcode.report.delete" in codes,
        versions="barcode.report.view_versions" in codes,
        note=True,
    )


def may_open_original(user: User) -> bool:
    """`origOk`: an approved report always leaves with its barcode (spec §4.2)."""
    codes = codes_for(user)
    return "barcode.report.manage" in codes or "barcode.report.final_approve" in codes


def visible_reports(user: User) -> QuerySet[Report]:
    """The reports the user may see at all; anything else does not exist for them."""
    codes = codes_for(user)
    reports = Report.objects.all()
    if "barcode.report.view_deleted" not in codes:
        reports = reports.exclude(status=S.DELETED)
    if "barcode.report.view_all" not in codes:
        reports = reports.filter(
            Q(responsible=user) | Q(approver=user) | Q(created_by=user)
        )
    return reports


def my_tasks(user: User) -> Q:
    """Spec §4.2 "My tasks"."""
    match = Q(responsible=user, status__in=MY_TASK_STATUSES) | Q(
        approver=user, status=S.UPLOADED
    )
    if has(user, "barcode.report.final_approve"):
        match |= Q(status=S.AWAITING_FINAL)
    return match


def members() -> QuerySet[User]:
    """Active accounts that may use the barcode section."""
    return (
        User.objects.filter(is_active=True)
        .filter(
            Q(is_superuser=True)
            | Q(
                roles__permissions__code="barcode.access",
                roles__permissions__is_active=True,
            )
        )
        .distinct()
    )


def final_users() -> QuerySet[User]:
    """Who receives the final-approval notifications (spec §4.2)."""
    return (
        User.objects.filter(is_active=True)
        .filter(
            Q(is_superuser=True)
            | Q(
                roles__permissions__code="barcode.report.final_approve",
                roles__permissions__is_active=True,
            )
        )
        .distinct()
    )
