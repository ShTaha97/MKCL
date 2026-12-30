"""P3: the barcode API under /api/v1/barcode/. Written first.

Every endpoint needs barcode.access (else 403 "permission_denied"); a report the
user may not see is 404. The verification token never appears in any response.
Errors use the usual envelope {code, detail[, fields]}.

types/                     GET (members), POST (barcode.type.manage)
types/<id>/                GET, PATCH, DELETE (barcode.type.manage; 409 in_use)
reports/                   GET ?q=&status=&type=&project=&office=&person=
                           &created_from=&created_to=&my_tasks=&restamp_candidates=
                           (50 per page, newest first); POST (barcode.report.create)
reports/export/            GET, same filters -> xlsx
reports/next-number/       GET ?type= -> {next, last}
reports/<id>/              GET (with flags), PATCH (number/type/office/project),
                           DELETE (-> status 6)
reports/<id>/people/       PATCH {responsible, approver}
reports/<id>/upload/       POST {file}   reupload/ POST {file}
reports/<id>/send/ reject/ {reason} final-approve/ restamp/   POST
reports/<id>/versions/     GET (barcode.report.view_versions)
reports/<id>/versions/<n>/ DELETE
reports/<id>/history/      GET    notes/ POST {text}
reports/<id>/download/     GET ?copy=original|stamped&version=&inline=
dashboard/  members/  jobs/ (GET, POST)  jobs/<id>/
"""

import io
from typing import Any

import pytest
from openpyxl import load_workbook

from apps.accounts.models import User
from apps.barcode import services
from apps.barcode.models import BulkJob, Report, ReportStatus, ReportType
from apps.master.models import Project

from .conftest import client_for, fresh, make_report, pdf_upload

pytestmark = pytest.mark.django_db

BASE = "/api/v1/barcode/"
S = ReportStatus


def url(path: str) -> str:
    return BASE + path


def streamed(response: Any) -> bytes:
    return b"".join(response.streaming_content)


@pytest.fixture
def report(
    engineer: User, manager: User, report_type: ReportType, project: Project
) -> Report:
    return make_report(
        engineer, report_type, project, responsible=engineer, approver=manager
    )


# Access -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "path",
    [
        "types/",
        "reports/",
        "reports/export/",
        "dashboard/",
        "members/",
        "reports/next-number/?type=1",
    ],
)
def test_section_access_is_required(outsider: User, path: str) -> None:
    response = client_for(outsider).get(url(path))
    assert response.status_code == 403
    assert response.json()["code"] == "permission_denied"


def test_signed_out_is_refused(report: Report) -> None:
    from rest_framework.test import APIClient

    response = APIClient().get(url(f"reports/{report.pk}/"))
    assert response.status_code in {401, 403}


def test_hidden_reports_do_not_exist_for_engineers(
    report: Report, engineer2: User
) -> None:
    client = client_for(engineer2)
    assert client.get(url(f"reports/{report.pk}/")).status_code == 404
    assert (
        client.post(url(f"reports/{report.pk}/notes/"), {"text": "x"}).status_code
        == 404
    )
    assert client.get(url("reports/")).json()["count"] == 0


# Reports ------------------------------------------------------------------------------


def test_create_and_read_with_flags_and_no_token(
    engineer: User, manager: User, report_type: ReportType, project: Project
) -> None:
    client = client_for(engineer)
    response = client.post(
        url("reports/"),
        {
            "number": "MGFD-100",
            "type": report_type.pk,
            "project": project.pk,
            "responsible": engineer.pk,
            "approver": manager.pk,
        },
        format="json",
    )
    assert response.status_code == 201, response.content
    data = response.json()
    created = Report.objects.get(pk=data["id"])
    assert data["status"] == S.IN_PROGRESS
    assert data["number"] == "MGFD-100"
    assert data["type"] == {"id": report_type.pk, "name": "تقرير تربة", "code": "MGFD"}
    assert data["project"]["customer"]["name"] == "محمد العميل"
    assert data["office"]["name"] == "مكتب الهندسة"
    assert data["responsible"] == {"id": engineer.pk, "display_name": "م. أحمد"}
    assert data["flags"] == {
        "edit": True,
        "editppl": True,
        "upload": True,
        "send": False,
        "reject": False,
        "final": False,
        "reup": False,
        "restamp": False,
        "delete": False,
        "vdel": False,
        "versions": False,
        "note": True,
    }
    assert data["may_open_original"] is False
    assert "token" not in data
    assert created.token not in response.content.decode()


def test_create_errors_use_field_codes(
    engineer: User, report_type: ReportType, project: Project
) -> None:
    make_report(engineer, report_type, project, number="MGFD-1")
    client = client_for(engineer)
    payload = {"number": "mgfd-1", "type": report_type.pk, "project": project.pk}
    response = client.post(url("reports/"), payload, format="json")
    assert response.status_code == 400
    assert response.json()["fields"]["number"][0]["code"] == "number_taken"
    payload["number"] = "رقم"
    response = client.post(url("reports/"), payload, format="json")
    assert response.json()["fields"]["number"][0]["code"] == "invalid_number"


def test_create_needs_the_create_code(
    report_type: ReportType, project: Project
) -> None:
    from apps.access.models import RoleAssignment
    from apps.access.tests.conftest import make_role

    reader = User.objects.create_user("reader")
    role = make_role("reader", "barcode.access", "barcode.report.view_all")
    RoleAssignment.objects.create(user=reader, role=role)
    response = client_for(reader).post(
        url("reports/"),
        {"number": "A-1", "type": report_type.pk, "project": project.pk},
        format="json",
    )
    assert response.status_code == 403
    assert client_for(reader).get(url("reports/")).status_code == 200


def test_list_rows_and_paging(
    engineer: User, report_type: ReportType, project: Project
) -> None:
    for index in range(55):
        make_report(engineer, report_type, project, number=f"MGFD-{index}")
    response = client_for(engineer).get(url("reports/"))
    data = response.json()
    assert data["count"] == 55
    assert len(data["results"]) == 50
    assert data["results"][0]["number"] == "MGFD-54"
    assert set(data["results"][0]) == {
        "id",
        "number",
        "type",
        "status",
        "project",
        "office",
        "responsible",
        "approver",
        "created_at",
        "confirmed_at",
        "has_file",
    }
    assert "no-store" in response["Cache-Control"]
    page = client_for(engineer).get(url("reports/?q=MGFD-1&page=1")).json()
    assert {row["number"] for row in page["results"]} >= {"MGFD-1", "MGFD-10"}


def test_list_filters_are_validated(engineer: User) -> None:
    response = client_for(engineer).get(url("reports/?status=9"))
    assert response.status_code == 400
    assert "status" in response.json()["fields"]


def test_edit_and_people(
    report: Report, engineer: User, engineer2: User, manager: User
) -> None:
    client = client_for(manager)
    response = client.patch(
        url(f"reports/{report.pk}/"), {"number": "MGFD-2"}, format="json"
    )
    assert response.status_code == 200
    assert response.json()["number"] == "MGFD-2"

    denied = client_for(engineer2).patch(
        url(f"reports/{report.pk}/people/"), {"approver": engineer2.pk}, format="json"
    )
    assert denied.status_code == 404
    response = client_for(engineer).patch(
        url(f"reports/{report.pk}/people/"),
        {"responsible": engineer2.pk},
        format="json",
    )
    assert response.status_code == 200
    assert response.json()["responsible"]["id"] == engineer2.pk


def test_edit_denied_code(report: Report, accountant: User) -> None:
    response = client_for(accountant).patch(
        url(f"reports/{report.pk}/"), {"number": "MGFD-3"}, format="json"
    )
    assert response.status_code == 403
    assert response.json()["code"] == "edit_denied"


# The chain through the API ----------------------------------------------------------


def test_approval_chain_and_downloads(
    report: Report, engineer: User, manager: User, final: User, accountant: User
) -> None:
    upload = pdf_upload(engineer)
    response = client_for(engineer).post(
        url(f"reports/{report.pk}/upload/"), {"file": str(upload.pk)}, format="json"
    )
    assert response.status_code == 200, response.content
    assert response.json()["status"] == S.UPLOADED
    assert response.json()["current_version"]["number"] == 1

    response = client_for(manager).post(url(f"reports/{report.pk}/send/"))
    assert response.json()["status"] == S.AWAITING_FINAL
    assert response.json()["flags"]["send"] is False

    response = client_for(final).post(url(f"reports/{report.pk}/final-approve/"))
    assert response.status_code == 200, response.content
    data = response.json()
    assert data["status"] == S.FINISHED
    assert data["confirmed"] is True
    assert data["served_version"] == 1
    assert data["flags"]["restamp"] is True  # final users may restamp any time
    assert fresh(report).token not in response.content.decode()

    stored = fresh(report).current_version
    assert stored is not None and stored.stamped is not None

    # The original, for someone who may open it.
    response = client_for(manager).get(url(f"reports/{report.pk}/download/"))
    assert response.status_code == 200
    assert response["Content-Type"] == "application/pdf"
    assert "no-store" in response["Cache-Control"]
    assert "r.pdf" in response["Content-Disposition"]
    original = streamed(response)
    assert original.startswith(b"%PDF")

    # Not a manager: the original of an approved report is the stamped copy.
    response = client_for(accountant).get(
        url(f"reports/{report.pk}/download/?copy=original&inline=true")
    )
    assert response.status_code == 200
    assert response["Content-Disposition"].startswith("inline")
    assert "MGFD-17956.pdf" in response["Content-Disposition"]
    assert streamed(response) != original

    response = client_for(engineer).get(
        url(f"reports/{report.pk}/download/?copy=stamped")
    )
    assert response.status_code == 200


def test_download_errors(report: Report, engineer: User, full: User) -> None:
    response = client_for(engineer).get(url(f"reports/{report.pk}/download/"))
    assert response.status_code == 404
    assert response.json()["code"] == "file_not_found"
    services.upload_file(engineer, report, pdf_upload(engineer))
    response = client_for(engineer).get(url(f"reports/{report.pk}/download/?version=1"))
    assert response.status_code == 403
    assert response.json()["code"] == "versions_denied"
    response = client_for(full).get(url(f"reports/{report.pk}/download/?version=5"))
    assert response.status_code == 404
    assert response.json()["code"] == "version_not_found"
    response = client_for(full).get(url(f"reports/{report.pk}/download/?version=1"))
    assert response.status_code == 200
    assert "(نسخة 1)" not in response["Content-Disposition"]  # original name kept


def test_reject_needs_a_reason(report: Report, engineer: User, manager: User) -> None:
    services.upload_file(engineer, report, pdf_upload(engineer))
    response = client_for(manager).post(
        url(f"reports/{report.pk}/reject/"), {"reason": "  "}, format="json"
    )
    assert response.status_code == 400
    assert "reason" in response.json()["fields"]
    response = client_for(manager).post(
        url(f"reports/{report.pk}/reject/"), {"reason": "ناقص"}, format="json"
    )
    assert response.json()["status"] == S.REJECTED


def test_engineer_cannot_approve_or_delete(
    report: Report, engineer: User, manager: User
) -> None:
    services.upload_file(engineer, report, pdf_upload(engineer))
    services.send(manager, report)
    client = client_for(engineer)
    response = client.post(url(f"reports/{report.pk}/final-approve/"))
    assert response.status_code == 403
    assert response.json()["code"] == "final_denied"
    response = client.delete(url(f"reports/{report.pk}/"))
    assert response.status_code == 403
    assert response.json()["code"] == "delete_denied"


def test_encrypted_pdf_error_code(
    report: Report, engineer: User, manager: User, final: User
) -> None:
    from .pdfs import encrypted_pdf

    services.upload_file(engineer, report, pdf_upload(engineer, encrypted_pdf()))
    services.send(manager, report)
    response = client_for(final).post(url(f"reports/{report.pk}/final-approve/"))
    assert response.status_code == 422
    assert response.json()["code"] == "pdf_encrypted"


def test_versions_history_notes_and_delete(
    report: Report, engineer: User, manager: User, final: User, full: User
) -> None:
    services.upload_file(engineer, report, pdf_upload(engineer))
    services.send(manager, report)
    services.final_approve(final, report)
    response = client_for(engineer).post(
        url(f"reports/{report.pk}/reupload/"),
        {"file": str(pdf_upload(engineer).pk)},
        format="json",
    )
    assert response.json()["status"] == S.AWAITING_FINAL
    assert response.json()["served_version"] == 1

    assert (
        client_for(engineer).get(url(f"reports/{report.pk}/versions/")).status_code
        == 403
    )
    versions = client_for(full).get(url(f"reports/{report.pk}/versions/")).json()
    assert [(v["number"], v["is_current"], v["is_live"]) for v in versions] == [
        (2, True, False),
        (1, False, True),
    ]
    response = client_for(full).delete(url(f"reports/{report.pk}/versions/1/"))
    assert response.status_code == 409
    assert response.json()["code"] == "version_live"

    response = client_for(manager).post(
        url(f"reports/{report.pk}/notes/"), {"text": "راجع الصفحة 3"}, format="json"
    )
    assert response.status_code == 201
    assert response.json()["kind"] == "note"
    entries = client_for(engineer).get(url(f"reports/{report.pk}/history/")).json()
    assert entries[0]["text"] == "تم إنشاء التقرير."
    assert entries[-1]["text"] == "راجع الصفحة 3"
    assert entries[-1]["author"]["id"] == manager.pk

    assert client_for(full).delete(url(f"reports/{report.pk}/")).status_code == 204
    assert fresh(report).status == S.DELETED
    assert client_for(full).get(url(f"reports/{report.pk}/")).status_code == 404


def test_next_number_endpoint(
    engineer: User, report_type: ReportType, project: Project
) -> None:
    make_report(engineer, report_type, project, number="MGFD-01530")
    response = client_for(engineer).get(
        url(f"reports/next-number/?type={report_type.pk}")
    )
    assert response.json() == {"next": "MGFD-01531", "last": "MGFD-01530"}


def test_export_has_the_visible_columns(
    report: Report, engineer: User, engineer2: User
) -> None:
    response = client_for(engineer).get(url("reports/export/?q=MGFD"))
    assert response.status_code == 200
    assert response["Content-Type"].startswith("application/vnd.openxmlformats")
    sheet = load_workbook(io.BytesIO(response.content)).active
    assert sheet is not None
    rows = list(sheet.iter_rows(values_only=True))
    assert rows[0][0] == "رقم التقرير"
    assert rows[1][:3] == ("MGFD-17956", "تقرير تربة", "قيد التنفيذ")
    assert rows[1][4] == "محمد العميل"
    other = client_for(engineer2).get(url("reports/export/"))
    other_sheet = load_workbook(io.BytesIO(other.content)).active
    assert other_sheet is not None
    assert len(list(other_sheet.iter_rows())) == 1


def test_dashboard_and_members(report: Report, engineer: User, outsider: User) -> None:
    data = client_for(engineer).get(url("dashboard/")).json()
    assert data["reports"] == 1
    assert data["by_status"]["1"] == 1
    assert data["my_tasks"] == 1
    members = client_for(engineer).get(url("members/")).json()
    ids = {member["id"] for member in members}
    assert engineer.pk in ids
    assert outsider.pk not in ids


# Types (D-114) ------------------------------------------------------------------------


def test_types_admin(full: User, engineer: User, manager: User) -> None:
    response = client_for(engineer).post(
        url("types/"), {"name": "خرسانة", "code": "MGCN"}, format="json"
    )
    assert response.status_code == 403
    response = client_for(full).post(
        url("types/"),
        {"name": "خرسانة", "code": "MGCN", "responsible_users": [engineer.pk]},
        format="json",
    )
    assert response.status_code == 201, response.content
    created = response.json()
    assert created["responsible_users"] == [
        {"id": engineer.pk, "display_name": "م. أحمد"}
    ]
    listed = client_for(engineer).get(url("types/")).json()
    assert [row["code"] for row in listed] == ["MGCN"]

    response = client_for(full).patch(
        url(f"types/{created['id']}/"), {"code": "bad code"}, format="json"
    )
    assert response.json()["fields"]["code"][0]["code"] == "invalid_code"
    response = client_for(full).patch(
        url(f"types/{created['id']}/"), {"is_archived": True}, format="json"
    )
    assert response.json()["is_archived"] is True


def test_type_in_use_cannot_be_deleted(
    full: User, report: Report, report_type: ReportType
) -> None:
    response = client_for(full).delete(url(f"types/{report_type.pk}/"))
    assert response.status_code == 409
    assert response.json()["code"] == "in_use"
    unused = ReportType.objects.create(name="x", code="X")
    assert client_for(full).delete(url(f"types/{unused.pk}/")).status_code == 204


# Bulk jobs ----------------------------------------------------------------------------


def test_bulk_jobs_api(
    django_capture_on_commit_callbacks: Any,
    report: Report,
    engineer: User,
    manager: User,
    final: User,
) -> None:
    services.upload_file(engineer, report, pdf_upload(engineer))
    services.send(manager, report)
    assert client_for(manager).post(url("jobs/"), {}, format="json").status_code == 403

    with django_capture_on_commit_callbacks(execute=True):
        response = client_for(final).post(
            url("jobs/"), {"action": "approve", "reports": [report.pk]}, format="json"
        )
    assert response.status_code == 201, response.content
    job_id = response.json()["id"]
    data = client_for(final).get(url(f"jobs/{job_id}/")).json()
    assert (data["state"], data["total"], data["done"], data["failed"]) == (
        "done",
        1,
        1,
        0,
    )
    assert data["failures"] == []
    assert fresh(report).status == S.FINISHED
    assert client_for(final).get(url("jobs/")).json()["count"] == 1

    response = client_for(final).post(
        url("jobs/"), {"action": "approve", "all_candidates": True}, format="json"
    )
    assert response.status_code == 400
    response = client_for(final).post(
        url("jobs/"), {"action": "restamp", "all_candidates": True}, format="json"
    )
    assert response.status_code == 201
    assert BulkJob.objects.count() == 2


def test_bulk_job_failures_name_the_report_and_stop_at_twenty(
    report: Report, final: User, django_assert_max_num_queries: Any
) -> None:
    """BG-1 (D-153): the screen lists the first 20 failures by report number."""
    gone = list(range(900_000, 900_030))
    job = BulkJob.objects.create(
        action="approve",
        state="done",
        report_ids=[report.pk, *gone],
        results={
            str(report.pk): "pdf_encrypted",
            **{str(i): "not_found" for i in gone},
        },
        created_by=final,
    )
    client = client_for(final)
    with django_assert_max_num_queries(8):
        data = client.get(url(f"jobs/{job.pk}/")).json()
    assert (data["total"], data["done"], data["failed"]) == (31, 0, 31)
    # In the job's own order; a report that no longer exists has no number.
    assert len(data["failures"]) == 20
    assert data["failures"][0] == {
        "report": report.pk,
        "number": report.number,
        "code": "pdf_encrypted",
    }
    assert data["failures"][1] == {"report": 900_000, "number": "", "code": "not_found"}
    assert data["failures"][-1]["report"] == 900_018
    listed = client.get(url("jobs/")).json()["results"][0]
    assert listed["failures"] == data["failures"]
