"""P3-T01..T03, T05: the report workflow through the services (spec §4.2).

Statuses: 0 جديد, 1 قيد التنفيذ, 2 منجز, 3 تم رفع التقرير, 4 تم رفض التقرير,
5 منتهي, 6 تم حذفه, 7 بانتظار الموافقة النهائية. Every new report starts at 1.
History lines and notification kinds follow the old system (A0 §4.4, §4.5).
"""

import io
from collections.abc import Callable
from typing import Any

import pytest
from django.core.files.storage import default_storage
from pypdf import PdfReader
from rest_framework.exceptions import APIException

from apps.accounts.models import User
from apps.barcode import policy, services
from apps.barcode.models import (
    EntryKind,
    Report,
    ReportStatus,
    ReportType,
    ReportVersion,
    digit_runs,
)
from apps.barcode.stamping import STAMP_VERSION
from apps.core.models import AuditEvent
from apps.master.models import EngineeringOffice, Project
from apps.notifications.models import Notification

from .conftest import VERIFY, fresh, make_report, pdf_upload
from .pdfs import encrypted_pdf

pytestmark = pytest.mark.django_db
S = ReportStatus


def code_of(error: APIException) -> str:
    detail: Any = error.detail
    if isinstance(detail, dict):
        first = next(iter(detail.values()))
        return str(first[0].code)
    return str(detail.code)


def raises(code: str, action: Callable[[], object]) -> None:
    with pytest.raises(APIException) as caught:
        action()
    assert code_of(caught.value) == code


def history(report: Report) -> list[str]:
    entries = report.entries.filter(kind=EntryKind.HISTORY).order_by("at", "pk")
    return list(entries.values_list("text", flat=True))


def notes(report: Report) -> list[str]:
    entries = report.entries.filter(kind=EntryKind.NOTE).order_by("at", "pk")
    return list(entries.values_list("text", flat=True))


def inbox(user: User) -> list[str]:
    return list(
        Notification.objects.filter(recipient=user)
        .order_by("created_at", "pk")
        .values_list("kind", flat=True)
    )


@pytest.fixture
def chain(
    engineer: User,
    manager: User,
    final: User,
    report_type: ReportType,
    project: Project,
) -> Report:
    """A report the engineer is responsible for and the manager approves."""
    return make_report(
        engineer, report_type, project, responsible=engineer, approver=manager
    )


def approve(report: Report, engineer: User, manager: User, final: User) -> Report:
    services.upload_file(engineer, report, pdf_upload(engineer))
    services.send(manager, report)
    return services.final_approve(final, report)


# Creating -------------------------------------------------------------------------


def test_new_report_starts_in_progress_with_a_token_and_history(
    chain: Report, engineer: User, manager: User, office: EngineeringOffice
) -> None:
    report = fresh(chain)
    assert report.status == S.IN_PROGRESS
    assert len(report.token) == 20
    int(report.token, 16)
    assert report.created_by == engineer
    assert report.touched is True
    # D-117: the office comes from the project.
    assert report.office == office
    assert history(report) == [
        "تم إنشاء التقرير.",
        "تم تعيين م. أحمد كموظف مسؤول.",
        "تم تعيين المدير كمشرف على التقرير.",
    ]
    assert AuditEvent.objects.filter(action="barcode.report.created").count() == 1


def test_create_notifies_responsible_and_approver_not_the_creator(
    django_capture_on_commit_callbacks: Any,
    engineer: User,
    engineer2: User,
    manager: User,
    report_type: ReportType,
    project: Project,
) -> None:
    with django_capture_on_commit_callbacks(execute=True):
        make_report(
            engineer, report_type, project, responsible=engineer2, approver=manager
        )
    assert inbox(engineer2) == ["barcode.report.new_for_you"]
    assert inbox(manager) == ["barcode.report.approver_assigned"]
    assert inbox(engineer) == []


def test_tokens_are_unique(
    engineer: User, report_type: ReportType, project: Project
) -> None:
    tokens = {
        make_report(engineer, report_type, project, number=f"MGFD-{n}").token
        for n in range(20)
    }
    assert len(tokens) == 20


@pytest.mark.parametrize(
    "number", ["M", "-MGFD", "MGFD 1", "تقرير-1", "A" * 40, "MG#1"]
)
def test_number_format_is_checked(
    engineer: User, report_type: ReportType, project: Project, number: str
) -> None:
    raises(
        "invalid_number",
        lambda: make_report(engineer, report_type, project, number=number),
    )


def test_number_is_unique_ignoring_case_among_reports_not_deleted(
    engineer: User, full: User, report_type: ReportType, project: Project
) -> None:
    first = make_report(engineer, report_type, project, number="MGQO-210/2")
    raises(
        "number_taken",
        lambda: make_report(engineer, report_type, project, number="mgqo-210/2"),
    )
    services.delete_report(full, first)
    again = make_report(engineer, report_type, project, number="mgqo-210/2")
    assert again.number == "mgqo-210/2"


def test_archived_type_or_project_cannot_be_linked(
    engineer: User, report_type: ReportType, project: Project
) -> None:
    report_type.is_archived = True
    report_type.save()
    raises("archived", lambda: make_report(engineer, report_type, project))


def test_people_must_be_section_members(
    engineer: User, outsider: User, report_type: ReportType, project: Project
) -> None:
    raises(
        "not_member",
        lambda: make_report(engineer, report_type, project, responsible=outsider),
    )


def test_office_can_be_left_empty_or_chosen(
    engineer: User, report_type: ReportType, project: Project
) -> None:
    other = EngineeringOffice.objects.create(name="آخر")
    chosen = make_report(engineer, report_type, project, number="A-1", office=other)
    empty = make_report(engineer, report_type, project, number="A-2", office=None)
    assert chosen.office == other
    assert empty.office is None


def test_digit_runs_for_number_search() -> None:
    assert digit_runs("MGFD-17956") == ("17956", "17956")
    assert digit_runs("MGQO-210/2") == ("210", "2")
    assert digit_runs("AB-000") == ("000", "0")
    assert digit_runs("ABC") == ("", "")


# The approval chain -------------------------------------------------------------


def test_full_approval_chain(
    django_capture_on_commit_callbacks: Any,
    chain: Report,
    engineer: User,
    manager: User,
    final: User,
) -> None:
    with django_capture_on_commit_callbacks(execute=True):
        services.upload_file(engineer, chain, pdf_upload(engineer))
    assert fresh(chain).status == S.UPLOADED
    assert inbox(manager)[-1] == "barcode.report.needs_review"

    with django_capture_on_commit_callbacks(execute=True):
        services.send(manager, chain)
    assert fresh(chain).status == S.AWAITING_FINAL
    assert inbox(final)[-1] == "barcode.report.awaiting_final"

    with django_capture_on_commit_callbacks(execute=True):
        services.final_approve(final, chain)
    report = fresh(chain)
    assert report.status == S.FINISHED
    assert report.confirmed is True
    assert report.confirmed_by == final
    assert report.confirmed_at is not None
    assert report.restamped is True
    assert report.stamp_version == STAMP_VERSION
    assert report.served_version == report.current_version
    assert inbox(engineer)[-1] == "barcode.report.approved_yours"
    assert inbox(manager)[-1] == "barcode.report.approved"
    assert history(report)[-4:] == [
        "تم رفع ملف التقرير.",
        "تم تغيير الحالة من قيد التنفيذ إلى تم رفع التقرير.",
        "تم إرسال التقرير للموافقة النهائية.",
        "تمت الموافقة النهائية وإنهاء التقرير.",
    ]
    actions = set(AuditEvent.objects.values_list("action", flat=True))
    assert {
        "barcode.report.uploaded",
        "barcode.report.sent",
        "barcode.report.approved",
    } <= actions


def test_final_approval_stamps_the_original_with_the_verify_link(
    chain: Report, engineer: User, manager: User, final: User
) -> None:
    report = approve(chain, engineer, manager, final)
    version = fresh(report).current_version
    assert version is not None
    assert version.stamped is not None
    assert version.original is not None
    assert version.stamped.pk != version.original.pk
    assert version.stamped.name == "confirmed-MGFD-17956.pdf"
    with default_storage.open(version.stamped.storage_key, "rb") as stored:
        reader = PdfReader(io.BytesIO(stored.read()))
    assert len(reader.pages) == 2
    page: Any = reader.pages[0]
    annotation = page["/Annots"][0].get_object()
    assert str(annotation["/A"]["/URI"]) == VERIFY + fresh(report).token
    assert "MGFD-17956 " in reader.pages[1].extract_text()


def test_encrypted_pdf_cannot_be_approved_and_nothing_changes(
    chain: Report, engineer: User, manager: User, final: User
) -> None:
    services.upload_file(engineer, chain, pdf_upload(engineer, encrypted_pdf()))
    services.send(manager, chain)
    raises("pdf_encrypted", lambda: services.final_approve(final, chain))
    assert fresh(chain).status == S.AWAITING_FINAL


def test_reject_needs_a_reason_kept_as_a_note(
    django_capture_on_commit_callbacks: Any,
    chain: Report,
    engineer: User,
    manager: User,
) -> None:
    services.upload_file(engineer, chain, pdf_upload(engineer))
    raises("reason_required", lambda: services.reject(manager, chain, "  \n "))
    assert fresh(chain).status == S.UPLOADED

    with django_capture_on_commit_callbacks(execute=True):
        services.reject(manager, chain, "الجدول ناقص")
    report = fresh(chain)
    assert report.status == S.REJECTED
    assert notes(report) == ["سبب الرفض: الجدول ناقص"]
    assert history(report)[-1] == "تم رفض التقرير."
    assert inbox(engineer)[-1] == "barcode.report.rejected"


def test_final_user_may_reject_while_awaiting_final(
    chain: Report, engineer: User, manager: User, final: User
) -> None:
    services.upload_file(engineer, chain, pdf_upload(engineer))
    services.send(manager, chain)
    services.reject(final, chain, "سبب")
    assert fresh(chain).status == S.REJECTED


def test_rejected_report_can_be_uploaded_again(
    chain: Report, engineer: User, manager: User
) -> None:
    services.upload_file(engineer, chain, pdf_upload(engineer))
    services.reject(manager, chain, "سبب")
    services.upload_file(engineer, chain, pdf_upload(engineer))
    report = fresh(chain)
    assert report.status == S.UPLOADED
    assert report.versions.count() == 2
    assert "تم حفظ النسخة السابقة رقم 1 ورفع نسخة جديدة من التقرير." in history(report)


# Versions and the live copy -------------------------------------------------------


def test_reupload_keeps_the_qr_on_the_last_approved_copy(
    django_capture_on_commit_callbacks: Any,
    chain: Report,
    engineer: User,
    manager: User,
    final: User,
) -> None:
    approve(chain, engineer, manager, final)
    approved = fresh(chain).served_version
    assert approved is not None

    with django_capture_on_commit_callbacks(execute=True):
        services.reupload_file(engineer, chain, pdf_upload(engineer))
    report = fresh(chain)
    assert report.status == S.AWAITING_FINAL
    assert report.confirmed is False
    assert report.served_version == approved
    assert report.current_version != approved
    assert inbox(final)[-1] == "barcode.report.awaiting_final"

    services.final_approve(final, report)
    report = fresh(chain)
    assert report.served_version == report.current_version
    assert report.served_version != approved


def test_live_versions_cannot_be_deleted_previous_ones_can(
    chain: Report, engineer: User, manager: User, final: User, full: User
) -> None:
    approve(chain, engineer, manager, final)
    services.reupload_file(engineer, chain, pdf_upload(engineer))
    # v1 is served by the QR, v2 is the current file.
    raises("version_live", lambda: services.delete_version(full, chain, 1))
    raises("version_live", lambda: services.delete_version(full, chain, 2))
    raises("version_not_found", lambda: services.delete_version(full, chain, 9))

    services.final_approve(final, chain)
    services.delete_version(full, chain, 1)
    version = ReportVersion.objects.get(report=chain, number=1)
    assert version.is_deleted is True
    assert version.deleted_by == full
    # Never hard-deleted: the files are still there.
    assert version.original is not None
    assert default_storage.exists(version.original.storage_key)
    assert history(fresh(chain))[-1] == "تم حذف النسخة السابقة رقم 1."
    raises("version_not_found", lambda: services.delete_version(full, chain, 1))


def test_only_full_users_delete_versions(
    chain: Report, engineer: User, manager: User
) -> None:
    services.upload_file(engineer, chain, pdf_upload(engineer))
    services.upload_file(engineer, chain, pdf_upload(engineer))
    raises("version_delete_denied", lambda: services.delete_version(manager, chain, 1))


def test_a_file_is_used_once_and_only_by_its_uploader(
    chain: Report, engineer: User, manager: User
) -> None:
    mine = pdf_upload(engineer)
    services.upload_file(engineer, chain, mine)
    raises("file_not_usable", lambda: services.upload_file(engineer, chain, mine))
    raises(
        "file_not_usable",
        lambda: services.upload_file(engineer, chain, pdf_upload(manager)),
    )


def test_restamp_keeps_status_and_approval_date(
    chain: Report, engineer: User, manager: User, final: User
) -> None:
    approve(chain, engineer, manager, final)
    Report.objects.filter(pk=chain.pk).update(stamp_version=1, old=True)
    before = fresh(chain)
    old_copy = before.served_version.stamped if before.served_version else None

    services.restamp(final, before)
    report = fresh(chain)
    assert report.status == S.FINISHED
    assert report.stamp_version == STAMP_VERSION
    assert report.confirmed_at == before.confirmed_at
    served = report.served_version
    assert served is not None
    assert served.stamped != old_copy
    # An imported report keeps the old system's copy (`qr_old`).
    assert served.old_stamped == old_copy
    assert history(report)[-1] == "تم تحديث باركود التقرير."


def test_restamp_needs_an_approved_report_and_the_code(
    chain: Report, engineer: User, manager: User, final: User
) -> None:
    raises("restamp_denied", lambda: services.restamp(final, chain))
    approve(chain, engineer, manager, final)
    raises("restamp_denied", lambda: services.restamp(manager, chain))


def test_delete_is_soft_and_full_only(
    chain: Report, engineer: User, manager: User, full: User
) -> None:
    raises("delete_denied", lambda: services.delete_report(manager, chain))
    services.delete_report(full, chain)
    report = fresh(chain)
    assert report.status == S.DELETED
    assert history(report)[-1] == "تم حذف التقرير."
    raises("delete_denied", lambda: services.delete_report(full, chain))


def test_notes_notify_responsible_and_approver(
    django_capture_on_commit_callbacks: Any,
    chain: Report,
    engineer: User,
    manager: User,
    accountant: User,
) -> None:
    with django_capture_on_commit_callbacks(execute=True):
        services.add_note(accountant, chain, "  ملاحظة\x00مهمة ")
    assert notes(fresh(chain)) == ["ملاحظة مهمة"]
    assert inbox(engineer)[-1] == "barcode.report.note_added"
    assert inbox(manager)[-1] == "barcode.report.note_added"
    raises("blank", lambda: services.add_note(accountant, chain, " "))


# Editing ------------------------------------------------------------------------


def test_edit_writes_one_history_line_per_change(
    chain: Report, manager: User, report_type: ReportType, project: Project
) -> None:
    other_type = ReportType.objects.create(name="خرسانة", code="MGCN")
    office = EngineeringOffice.objects.create(name="مكتب آخر")
    services.update_report(
        manager,
        chain,
        {"number": "MGCN-5", "type": other_type, "office": office, "project": project},
    )
    report = fresh(chain)
    assert (report.number, report.type, report.office) == ("MGCN-5", other_type, office)
    assert history(report)[-3:] == [
        "تم تغيير رقم التقرير من MGFD-17956 إلى MGCN-5.",
        "تم تغيير نوع التقرير.",
        "تم تغيير المكتب الهندسي.",
    ]


def test_new_project_brings_its_office(
    chain: Report, manager: User, customer: Any
) -> None:
    office = EngineeringOffice.objects.create(name="مكتب المشروع الجديد")
    other = Project.objects.create(name="عمارة", customer=customer, office=office)
    services.update_report(manager, chain, {"project": other})
    report = fresh(chain)
    assert report.project == other
    assert report.office == office
    assert history(report)[-2:] == ["تم تغيير المشروع.", "تم تغيير المكتب الهندسي."]


def test_creator_edits_only_while_new_or_in_progress(
    chain: Report, engineer: User, manager: User
) -> None:
    services.update_report(engineer, chain, {"number": "MGFD-1"})
    services.upload_file(engineer, chain, pdf_upload(engineer))
    raises(
        "edit_denied",
        lambda: services.update_report(engineer, chain, {"number": "MGFD-2"}),
    )
    # Sending the same values is not a change.
    services.update_report(engineer, chain, {"number": "MGFD-1"})


def test_nobody_edits_finished_reports_fields(
    chain: Report, engineer: User, manager: User, final: User
) -> None:
    approve(chain, engineer, manager, final)
    raises(
        "edit_denied",
        lambda: services.update_report(manager, chain, {"number": "X-1"}),
    )


def test_people_changes_history_and_notifications(
    django_capture_on_commit_callbacks: Any,
    chain: Report,
    engineer: User,
    engineer2: User,
    manager: User,
) -> None:
    with django_capture_on_commit_callbacks(execute=True):
        services.change_people(
            engineer, chain, {"responsible": engineer2, "approver": None}
        )
    report = fresh(chain)
    assert report.responsible == engineer2
    assert report.approver is None
    assert history(report)[-2:] == [
        "تم تغيير الموظف المسؤول من م. أحمد إلى م. سالم.",
        "تمت إزالة مشرف التقرير.",
    ]
    assert inbox(engineer2) == ["barcode.report.responsible_assigned"]
    assert AuditEvent.objects.filter(action="barcode.report.people_changed").exists()


def test_people_can_change_after_finish_but_not_by_others(
    chain: Report,
    engineer: User,
    engineer2: User,
    manager: User,
    final: User,
    full: User,
) -> None:
    approve(chain, engineer, manager, final)
    # The approver (a manager without full rights) may not.
    raises(
        "people_denied",
        lambda: services.change_people(manager, chain, {"approver": final}),
    )
    services.change_people(full, chain, {"approver": final})
    assert fresh(chain).approver == final


# Flags (spec §4.2 table) ------------------------------------------------------------


def test_flags_for_each_role_on_an_uploaded_report(
    chain: Report,
    engineer: User,
    engineer2: User,
    manager: User,
    accountant: User,
    full: User,
    final: User,
) -> None:
    services.upload_file(engineer, chain, pdf_upload(engineer))
    report = fresh(chain)

    mine = policy.flags(engineer, report)
    assert (mine.upload, mine.send, mine.reject, mine.edit, mine.editppl) == (
        True,
        False,
        False,
        False,
        True,
    )
    approver = policy.flags(manager, report)
    assert (approver.send, approver.reject, approver.edit, approver.final) == (
        True,
        True,
        True,
        False,
    )
    assert approver.delete is False
    counting = policy.flags(accountant, report)
    assert (counting.send, counting.edit, counting.upload) == (False, False, False)
    replacing = policy.flags(full, report)
    assert (replacing.upload, replacing.delete, replacing.vdel) == (True, True, True)
    assert replacing.versions is True
    boss = policy.flags(final, report)
    assert (boss.send, boss.reject, boss.final) == (True, True, False)


def test_first_upload_is_by_the_responsible_employee_only(
    chain: Report, full: User
) -> None:
    raises("upload_denied", lambda: services.upload_file(full, chain, pdf_upload(full)))


def test_send_and_final_rules(
    chain: Report, engineer: User, manager: User, accountant: User, final: User
) -> None:
    services.upload_file(engineer, chain, pdf_upload(engineer))
    raises("send_denied", lambda: services.send(accountant, chain))
    raises("final_denied", lambda: services.final_approve(final, chain))
    services.send(manager, chain)
    raises("final_denied", lambda: services.final_approve(manager, chain))
    raises("send_denied", lambda: services.send(manager, chain))


def test_imported_done_status_cannot_be_uploaded(chain: Report, engineer: User) -> None:
    Report.objects.filter(pk=chain.pk).update(status=S.DONE)
    raises(
        "upload_denied",
        lambda: services.upload_file(engineer, chain, pdf_upload(engineer)),
    )


def test_superuser_counts_as_final_and_full(chain: Report, engineer: User) -> None:
    root = User.objects.create_superuser("root")
    services.upload_file(engineer, chain, pdf_upload(engineer))
    flags = policy.flags(root, fresh(chain))
    assert flags.send and flags.reject and flags.delete and flags.upload
    assert policy.may_open_original(root)


# Engineers' view ------------------------------------------------------------------


def test_engineer_sees_only_their_own_reports(
    engineer: User,
    engineer2: User,
    manager: User,
    accountant: User,
    report_type: ReportType,
    project: Project,
) -> None:
    created = make_report(engineer, report_type, project, number="A-1")
    responsible = make_report(
        manager, report_type, project, number="A-2", responsible=engineer
    )
    approving = make_report(
        manager, report_type, project, number="A-3", approver=engineer
    )
    other = make_report(engineer2, report_type, project, number="A-4")
    seen = set(policy.visible_reports(engineer).values_list("pk", flat=True))
    assert seen == {created.pk, responsible.pk, approving.pk}
    assert other.pk in policy.visible_reports(accountant).values_list("pk", flat=True)


def test_deleted_reports_are_seen_only_with_view_deleted(
    chain: Report, manager: User, full: User
) -> None:
    services.delete_report(full, chain)
    assert not policy.visible_reports(manager).filter(pk=chain.pk).exists()
    root = User.objects.create_superuser("root")
    assert policy.visible_reports(root).filter(pk=chain.pk).exists()
