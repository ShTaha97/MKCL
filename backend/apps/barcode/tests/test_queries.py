"""P3-T02, T06: next number, list search and filters, "my tasks", the dashboard.

Spec §4.2 and A0 §5.2-5.3; corrected counters per D-014.
"""

from datetime import timedelta
from typing import Any

import pytest
from django.utils import timezone

from apps.accounts.models import User
from apps.barcode import queries, services
from apps.barcode.models import Report, ReportStatus, ReportType
from apps.master.models import Customer, EngineeringOffice, Project

from .conftest import make_report

pytestmark = pytest.mark.django_db
S = ReportStatus


def numbers(found: Any) -> set[str]:
    return set(found.values_list("number", flat=True))


def set_status(report: Report, status: int) -> None:
    Report.objects.filter(pk=report.pk).update(status=status)


# Next number ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("existing", "expected"),
    [
        (["MGQO-01530"], ("MGQO-01531", "MGQO-01530")),
        (["MGQO-210/2"], ("MGQO-210/3", "MGQO-210/2")),
        # The highest with the same prefix and suffix, not just the newest.
        (["MGFD-17960", "MGFD-17956"], ("MGFD-17961", "MGFD-17960")),
        (["MGFD-99", "XX-500", "MGFD-100"], ("MGFD-101", "MGFD-100")),
        (["MGFD-0999"], ("MGFD-1000", "MGFD-0999")),
        (["NODIGITS"], ("", "NODIGITS")),
    ],
)
def test_next_number(
    engineer: User,
    report_type: ReportType,
    project: Project,
    existing: list[str],
    expected: tuple[str, str],
) -> None:
    start = timezone.now() - timedelta(days=10)
    for offset, number in enumerate(existing):
        report = make_report(engineer, report_type, project, number=number)
        # The first listed is the newest.
        Report.objects.filter(pk=report.pk).update(
            created_at=start - timedelta(hours=offset)
        )
    result = services.next_number(report_type)
    assert (result["next"], result["last"]) == expected


def test_next_number_ignores_deleted_and_other_types(
    engineer: User, full: User, report_type: ReportType, project: Project
) -> None:
    assert services.next_number(report_type) == {"next": "", "last": ""}
    other = ReportType.objects.create(name="آخر", code="MGCN")
    make_report(engineer, other, project, number="MGCN-900")
    deleted = make_report(engineer, report_type, project, number="MGFD-50")
    make_report(engineer, report_type, project, number="MGFD-10")
    services.delete_report(full, deleted)
    assert services.next_number(report_type)["next"] == "MGFD-11"


# Search -----------------------------------------------------------------------------


@pytest.fixture
def register(
    engineer: User,
    report_type: ReportType,
    customer: Customer,
    office: EngineeringOffice,
) -> dict[str, Report]:
    other_customer = Customer.objects.create(
        code="FGHJK5678", name="شركة الإنشاءات", mobile="0509998877"
    )
    villa = Project.objects.create(name="فيلا الروضة", customer=customer, office=office)
    tower = Project.objects.create(name="برج العزيزية", customer=other_customer)
    return {
        "a": make_report(engineer, report_type, villa, number="MGFD-17956"),
        "b": make_report(engineer, report_type, tower, number="MGQO-210/2"),
        "c": make_report(engineer, report_type, tower, number="12345-AB"),
    }


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("179", {"MGFD-17956"}),  # start of the last digit run
        ("2", {"MGQO-210/2"}),  # last run "2" (and first run "210")
        ("21", {"MGQO-210/2"}),  # start of the first digit run
        ("956", set()),  # not a start
        ("١٢٣", {"12345-AB"}),  # Arabic-Indic digits
        ("0509998877", {"MGQO-210/2", "12345-AB"}),  # a customer mobile
        ("05099", {"MGQO-210/2", "12345-AB"}),  # starts with 0, 3+ digits
        ("+966 50 999 8877", {"MGQO-210/2", "12345-AB"}),
        ("mgqo", {"MGQO-210/2"}),  # number text
        ("الروضه", {"MGFD-17956"}),  # project, normalised
        ("الانشاءات", {"MGQO-210/2", "12345-AB"}),  # customer
        ("مكتب الهندسة", {"MGFD-17956"}),  # office
        ("لا شيء", set()),
    ],
)
def test_search(
    register: dict[str, Report], engineer: User, query: str, expected: set[str]
) -> None:
    assert numbers(queries.filtered(engineer, {"q": query})) == expected


def test_list_is_newest_first(register: dict[str, Report], engineer: User) -> None:
    found = list(queries.filtered(engineer, {}).values_list("number", flat=True))
    assert found == ["12345-AB", "MGQO-210/2", "MGFD-17956"]


def test_filters(
    register: dict[str, Report], engineer: User, manager: User, report_type: ReportType
) -> None:
    set_status(register["b"], S.UPLOADED)
    assert numbers(queries.filtered(engineer, {"status": 3})) == {"MGQO-210/2"}
    assert numbers(queries.filtered(engineer, {"type": report_type.pk})) == {
        "MGFD-17956",
        "MGQO-210/2",
        "12345-AB",
    }
    project = register["a"].project
    assert project is not None
    assert numbers(queries.filtered(engineer, {"project": project.pk})) == {
        "MGFD-17956"
    }
    Report.objects.filter(pk=register["c"].pk).update(approver=manager)
    assert numbers(queries.filtered(manager, {"person": manager.pk})) == {"12345-AB"}
    today = timezone.localdate()
    Report.objects.filter(pk=register["a"].pk).update(
        created_at=timezone.now() - timedelta(days=30)
    )
    recent = queries.filtered(engineer, {"created_from": today - timedelta(days=1)})
    assert numbers(recent) == {"MGQO-210/2", "12345-AB"}
    old = queries.filtered(engineer, {"created_to": today - timedelta(days=2)})
    assert numbers(old) == {"MGFD-17956"}


def test_my_tasks(
    engineer: User,
    manager: User,
    final: User,
    report_type: ReportType,
    project: Project,
) -> None:
    def report(number: str, status: int, **people: User) -> Report:
        made = make_report(manager, report_type, project, number=number, **people)
        set_status(made, status)
        return made

    report("T-1", S.IN_PROGRESS, responsible=engineer)
    report("T-2", S.REJECTED, responsible=engineer)
    report("T-3", S.UPLOADED, responsible=engineer)
    report("T-4", S.UPLOADED, approver=manager)
    report("T-5", S.AWAITING_FINAL, approver=manager)
    report("T-6", S.NEW, responsible=engineer)

    assert numbers(queries.filtered(engineer, {"my_tasks": True})) == {
        "T-1",
        "T-2",
        "T-6",
    }
    assert numbers(queries.filtered(manager, {"my_tasks": True})) == {"T-4"}
    assert numbers(queries.filtered(final, {"my_tasks": True})) == {"T-5"}


# Dashboard (D-014) --------------------------------------------------------------------


def test_dashboard_counts_each_status_and_hides_deleted(
    engineer: User,
    manager: User,
    full: User,
    report_type: ReportType,
    project: Project,
) -> None:
    statuses = [S.IN_PROGRESS, S.IN_PROGRESS, S.UPLOADED, S.FINISHED, S.DONE, S.NEW]
    for index, status in enumerate(statuses):
        made = make_report(
            manager, report_type, project, number=f"D-{index}", responsible=engineer
        )
        set_status(made, status)
    services.delete_report(
        full, make_report(manager, report_type, project, number="D-X")
    )

    counts = queries.dashboard(manager)
    assert counts["reports"] == 6
    assert counts["by_status"] == {
        "0": 1,
        "1": 2,
        "2": 1,
        "3": 1,
        "4": 0,
        "5": 1,
        "7": 0,
    }
    assert counts["customers"] == 1
    assert counts["projects"] == 1
    assert counts["users"] >= 3
    assert queries.dashboard(engineer)["my_tasks"] == 3


def test_engineer_dashboard_counts_only_their_reports(
    engineer: User, engineer2: User, report_type: ReportType, project: Project
) -> None:
    make_report(engineer, report_type, project, number="E-1")
    make_report(engineer2, report_type, project, number="E-2")
    assert queries.dashboard(engineer)["reports"] == 1
