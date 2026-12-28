"""Shared fixtures for the barcode tests (P3, written first).

People hold the seeded roles, so the tests also check how the old barcode roles
map onto permission codes (docs/permissions.md):
- engineer: "Barcode: engineer" (bcr 4) - sees only their own reports;
- manager: "Barcode: manager" (bcr 5) - a manager, sees all;
- accountant: "Barcode: accountant" (bcr 3) - sees all, not a manager;
- full: "Barcode: manager" + "Barcode: full rights" (an old bcfull account);
- final: "Barcode: final approver" (the old executive director, oid 8).
Files live in memory for the tests.
"""

from collections.abc import Iterator
from typing import Any

import pytest
from django.test import override_settings
from rest_framework.test import APIClient

from apps.access.tests.conftest import client_for, grant
from apps.accounts.models import User
from apps.barcode.models import Report, ReportType
from apps.core import files
from apps.core.models import FileKind, StoredFile
from apps.master.models import Customer, EngineeringOffice, Project

from .pdfs import make_pdf

MEMORY_STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
VERIFY = "https://verify.example.test/v?n="


@pytest.fixture(autouse=True)
def _memory_files() -> Iterator[None]:
    with override_settings(STORAGES=MEMORY_STORAGES, MKCL_VERIFY_URL=VERIFY):
        yield


def person(username: str, *roles: str, display_name: str = "") -> User:
    user = User.objects.create_user(username, display_name=display_name or username)
    grant(user, *roles)
    return user


@pytest.fixture
def engineer() -> User:
    return person("eng", "barcode_engineer", display_name="م. أحمد")


@pytest.fixture
def engineer2() -> User:
    return person("eng2", "barcode_engineer", display_name="م. سالم")


@pytest.fixture
def manager() -> User:
    return person("mgr", "barcode_manager", display_name="المدير")


@pytest.fixture
def accountant() -> User:
    return person("acc", "barcode_accountant")


@pytest.fixture
def full() -> User:
    return person("full", "barcode_manager", "barcode_full")


@pytest.fixture
def final() -> User:
    return person("exec", "barcode_final_approver", display_name="م. عبدالله")


@pytest.fixture
def outsider() -> User:
    return person("lab", "lab_access")


@pytest.fixture
def report_type() -> ReportType:
    return ReportType.objects.create(name="تقرير تربة", code="MGFD")


@pytest.fixture
def office() -> EngineeringOffice:
    created: EngineeringOffice = EngineeringOffice.objects.create(name="مكتب الهندسة")
    return created


@pytest.fixture
def customer() -> Customer:
    created: Customer = Customer.objects.create(
        code="ABCDE1234", name="محمد العميل", mobile="0551234567"
    )
    return created


@pytest.fixture
def project(customer: Customer, office: EngineeringOffice) -> Project:
    created: Project = Project.objects.create(
        name="فيلا الروضة", customer=customer, office=office
    )
    return created


def pdf_upload(
    user: User, data: bytes | None = None, name: str = "r.pdf"
) -> StoredFile:
    """A finished upload of `user`, as the chunked upload leaves it."""
    return files.store_bytes(
        data if data is not None else make_pdf(2),
        name=name,
        kind=FileKind.PDF,
        user=user,
    )


def make_report(
    creator: User,
    report_type: ReportType,
    project: Project,
    *,
    number: str = "MGFD-17956",
    responsible: User | None = None,
    approver: User | None = None,
    **extra: Any,
) -> Report:
    from apps.barcode import services

    data: dict[str, Any] = {
        "number": number,
        "type": report_type,
        "project": project,
        "responsible": responsible,
        "approver": approver,
        **extra,
    }
    return services.create_report(creator, data)


def fresh(report: Report) -> Report:
    return Report.objects.get(pk=report.pk)


__all__ = ["APIClient", "client_for", "fresh", "make_report", "pdf_upload", "person"]
