"""Reading the register: list filters, search and the dashboard (spec §4.2, D-014).

Matching only, never changes. Every query starts from what the user may see.
"""

import re
from datetime import date
from typing import Any, TypedDict

from django.db.models import Count, Q, QuerySet

from apps.accounts.models import User
from apps.core.text import looks_like_phone, phone_key, search_key, to_latin_digits
from apps.master.models import Customer, Project

from . import policy, stamping
from .models import Report, ReportStatus

_NUMBER_QUERY = re.compile(r"[0-9]{1,8}")
S = ReportStatus


def with_relations(reports: QuerySet[Report]) -> QuerySet[Report]:
    return reports.select_related(
        "type",
        "project__customer",
        "office",
        "responsible",
        "approver",
        "created_by",
        "confirmed_by",
        "current_version",
        "served_version",
    )


def search(found: QuerySet[Report], query: str) -> QuerySet[Report]:
    """1-8 digits: the start of the number's last or first digit run. A phone-like
    query: customer mobiles. Anything else: number, customer, office and project.
    """
    text = to_latin_digits(query).strip()
    if not text:
        return found
    match = Q()
    if _NUMBER_QUERY.fullmatch(text):
        match = Q(number_last_digits__startswith=text) | Q(
            number_first_digits__startswith=text
        )
    else:
        match = Q(number__icontains=text)
        if key := search_key(text):
            match |= (
                Q(project__customer__name_key__contains=key)
                | Q(office__name_key__contains=key)
                | Q(project__name_key__contains=key)
            )
    if looks_like_phone(text) and (phone := phone_key(text)):
        match |= Q(project__customer__mobile_key__contains=phone) | Q(
            project__customer__mobile2_key__contains=phone
        )
    return found.filter(match)


def filtered(user: User, wanted: dict[str, Any]) -> QuerySet[Report]:
    """The list as the user asked for it, newest first."""
    reports = policy.visible_reports(user)
    if "status" in wanted:
        reports = reports.filter(status=wanted["status"])
    for name in ("type", "project", "office"):
        if name in wanted:
            reports = reports.filter(**{f"{name}_id": wanted[name]})
    if "person" in wanted:
        person = wanted["person"]
        reports = reports.filter(Q(responsible_id=person) | Q(approver_id=person))
    created_from: date | None = wanted.get("created_from")
    if created_from is not None:
        reports = reports.filter(created_at__date__gte=created_from)
    created_to: date | None = wanted.get("created_to")
    if created_to is not None:
        reports = reports.filter(created_at__date__lte=created_to)
    if wanted.get("my_tasks"):
        reports = reports.filter(policy.my_tasks(user))
    if wanted.get("restamp_candidates"):
        reports = reports.filter(
            status=S.FINISHED,
            confirmed=True,
            served_version__isnull=False,
            stamp_version__lt=stamping.STAMP_VERSION,
        )
    if query := wanted.get("q"):
        reports = search(reports, query)
    return with_relations(reports).order_by("-created_at", "-pk")


class Dashboard(TypedDict):
    reports: int
    by_status: dict[str, int]
    my_tasks: int
    customers: int
    projects: int
    users: int


def dashboard(user: User) -> Dashboard:
    """D-014: counts per status; the legacy statuses 0/2 count toward the total.

    Deleted reports are left out of every count.
    """
    visible = policy.visible_reports(user).exclude(status=S.DELETED)
    rows = visible.values("status").annotate(count=Count("pk")).order_by()
    by_status = {str(value): 0 for value in S.values if value != S.DELETED}
    for row in rows:
        by_status[str(row["status"])] = row["count"]
    return {
        "reports": sum(by_status.values()),
        "by_status": by_status,
        "my_tasks": visible.filter(policy.my_tasks(user)).count(),
        "customers": Customer.objects.filter(is_archived=False).count(),
        "projects": Project.objects.filter(is_archived=False).count(),
        "users": policy.members().count(),
    }
