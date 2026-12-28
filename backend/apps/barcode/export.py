"""The Excel export of the filtered report list (D-116: kept simple).

openpyxl is imported inside the function: the rest of the system keeps working
where it is not installed yet.
"""

import io
from collections.abc import Iterable

from django.utils import timezone

from .models import Report, ReportStatus

MAX_ROWS = 20_000
HEADERS = (
    "رقم التقرير",
    "النوع",
    "الحالة",
    "المشروع",
    "العميل",
    "المكتب الهندسي",
    "الموظف المسؤول",
    "المشرف",
    "تاريخ الإنشاء",
    "تاريخ الاعتماد",
)


def _name(user: object) -> str:
    return str(user) if user is not None else ""


def workbook(reports: Iterable[Report]) -> bytes:
    """The list's visible columns, one row per report, in the list's order."""
    from openpyxl import Workbook

    book = Workbook(write_only=True)
    sheet = book.create_sheet("التقارير")
    sheet.sheet_view.rightToLeft = True
    sheet.append(list(HEADERS))
    for report in reports:
        project = report.project
        customer = project.customer if project is not None else None
        confirmed = report.confirmed_at
        sheet.append(
            [
                report.number,
                report.type.name,
                str(ReportStatus(report.status).label),
                project.name if project is not None else "",
                customer.name if customer is not None else "",
                report.office.name if report.office is not None else "",
                _name(report.responsible),
                _name(report.approver),
                timezone.localdate(report.created_at),
                timezone.localdate(confirmed) if confirmed is not None else None,
            ]
        )
    output = io.BytesIO()
    book.save(output)
    return output.getvalue()
