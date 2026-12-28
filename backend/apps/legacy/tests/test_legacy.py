"""P4-T02..T04: fake old data -> import -> check. Written first.

Fake data only (D-002): the generator invents every record. Files live in memory.
"""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from django.contrib.auth import authenticate
from django.core.files.storage import default_storage
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import override_settings

from apps.accounts.models import User
from apps.barcode import services as barcode
from apps.barcode.models import EntryKind, Report, ReportStatus, ReportType
from apps.core.models import AuditEvent, StoredFile
from apps.legacy import oldformat as old
from apps.legacy.checker import check
from apps.legacy.generator import FAKE_LOGIN, Counts, generate
from apps.legacy.importer import MISSING_CUSTOMER_NAME, ImportReport, run_import
from apps.legacy.models import LegacyLink
from apps.master import services as master
from apps.master.models import Customer, EngineeringOffice, Project
from apps.verify import services as verify

pytestmark = pytest.mark.django_db

MEMORY_STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
SMALL = Counts(users=6, types=3, offices=4, customers=10, projects=12, reports=20)


@pytest.fixture(autouse=True)
def _memory_files() -> Iterator[None]:
    with override_settings(STORAGES=MEMORY_STORAGES):
        yield


@pytest.fixture
def source(tmp_path: Path) -> Path:
    return generate(tmp_path / "old", counts=SMALL, seed=7)


@pytest.fixture
def imported(source: Path) -> ImportReport:
    return run_import(source)


def old_report(source: Path, report_id: int) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(
        (source / "bc" / "reports" / f"{report_id}.json").read_text(encoding="utf-8")
    )
    return data


def save_old_report(source: Path, report: dict[str, Any]) -> None:
    path = source / "bc" / "reports" / f"{report['id']}.json"
    path.write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")


def stored_count() -> int:
    return StoredFile.objects.count()


def everything() -> dict[str, int]:
    return {
        "users": User.objects.count(),
        "types": ReportType.objects.count(),
        "offices": EngineeringOffice.objects.count(),
        "customers": Customer.objects.count(),
        "projects": Project.objects.count(),
        "reports": Report.objects.count(),
        "files": stored_count(),
        "audit_lines": AuditEvent.objects.filter(action="legacy.audit_line").count(),
    }


# The generator (P4-T02) ------------------------------------------------------------


def all_files(root: Path) -> dict[str, bytes]:
    return {
        str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()
    }


def test_the_generator_is_deterministic_and_mirrors_the_layout(tmp_path: Path) -> None:
    first = generate(tmp_path / "a", counts=SMALL, seed=3)
    second = generate(tmp_path / "b", counts=SMALL, seed=3)
    other = generate(tmp_path / "c", counts=SMALL, seed=4)

    assert all_files(first) == all_files(second)
    assert all_files(first) != all_files(other)
    layout = old.Layout(first)
    for name in (
        "index",
        "types",
        "offices",
        "customers",
        "projects",
        "deleted",
        "seq",
        "tok",
    ):
        assert layout.bc_file(name).is_file(), name
    assert layout.users.is_file()
    assert layout.audit_log.is_file()
    assert len(list(layout.reports_dir.glob("*.json"))) == SMALL.reports
    assert list((first / "bc" / "bin").rglob("*.pdf"))
    assert list((first / "import" / "files").rglob("*.pdf"))
    pdf = next((first / "bc" / "files").rglob("*.pdf")).read_bytes()
    assert pdf.startswith(b"%PDF-")


def test_every_generated_name_is_marked_fake(source: Path) -> None:
    for name in ("customers", "offices", "projects", "types"):
        rows = old.records(old.read_json(old.Layout(source).bc_file(name), {}))
        assert rows
        assert all("تجريبي" in row["name"] for row in rows.values()), name
    accounts = json.loads((source / "users.json").read_text(encoding="utf-8"))
    assert all("تجريبي" in a["name"] for a in accounts.values())
    assert all(
        a.get("email", "x@example.test").endswith("@example.test")
        for a in accounts.values()
    )


def test_the_command_writes_only_into_an_empty_folder(tmp_path: Path) -> None:
    out = tmp_path / "fake"
    call_command("make_fake_legacy", str(out), "--reports", "3", "--seed", "2")
    assert (out / "users.json").is_file()

    with pytest.raises(CommandError):
        call_command("make_fake_legacy", str(out))


# The import (P4-T03) -----------------------------------------------------------


def test_the_round_trip_imports_every_record(
    source: Path, imported: ImportReport
) -> None:
    assert imported.complete
    counts = imported.counts
    assert counts["report"].created == SMALL.reports
    assert counts["user"].created == SMALL.users + 4
    assert counts["type"].created == SMALL.types
    assert counts["office"].created == SMALL.offices
    assert counts["customer"].created == SMALL.customers
    assert counts["project"].created == SMALL.projects
    assert Report.objects.filter(old=True, touched=False).count() == SMALL.reports
    assert counts["audit_log"].created > 0
    assert check(source).ok, check(source).problems


def test_accounts_keep_hashes_versions_and_get_roles(imported: ImportReport) -> None:
    admin = User.objects.get(username="admin")
    assert admin.is_superuser
    assert admin.password_version == 3
    assert admin.password.startswith("bcrypt_php$$2y$")
    assert authenticate(username="admin", password=FAKE_LOGIN) == admin
    # The executive role was treated as admin (D-042).
    assert User.objects.get(username="abdullah").is_superuser

    executive = User.objects.get(legacy_id=old.EXEC_OLD_ID)
    roles = set(executive.roles.values_list("legacy_key", flat=True))
    assert roles == {"bcr:0", "final"}
    assert executive.email == "exec@example.test"
    assert executive.username == "exec"
    # Old e-mail accounts sign in with the e-mail, as before.
    assert User.objects.get_by_login("exec@example.test").check_password(FAKE_LOGIN)

    no_password = User.objects.get(username="driller")
    assert not no_password.has_usable_password()
    assert no_password.is_active is False
    assert set(no_password.roles.values_list("legacy_key", flat=True)) == {"lab"}

    must = User.objects.get(email="user2@example.test")
    assert must.must_change_password
    assert must.legacy_id == 102
    assert must.barcode_display_name


def test_master_data_is_unified_with_deleted_records_archived(
    imported: ImportReport,
) -> None:
    assert Customer.objects.filter(is_archived=True, legacy_barcode_id__isnull=False)
    assert EngineeringOffice.objects.filter(is_archived=True).count() == 1
    assert Project.objects.filter(is_archived=True).count() == 1
    orphan = Project.objects.get(legacy_barcode_id=SMALL.projects)
    assert orphan.customer.name == MISSING_CUSTOMER_NAME
    assert orphan.customer.is_archived
    first, third = (
        Customer.objects.get(legacy_barcode_id=1),
        Customer.objects.get(legacy_barcode_id=3),
    )
    assert first.id_number and not third.id_number
    assert imported.warning_totals["customer_id_number_duplicate"] == 1
    assert imported.warning_totals["project_customer_missing"] == 1
    # D-132: the old land number is kept on the project.
    assert "project_land_number_not_kept" not in imported.warning_totals
    assert all(p.land_number for p in Project.objects.exclude(legacy_barcode_id=None))
    assert all(c.code for c in Customer.objects.all())


def test_tokens_are_kept_exactly_and_resolve(
    source: Path, imported: ImportReport
) -> None:
    for path in (source / "bc" / "reports").glob("*.json"):
        record = json.loads(path.read_text(encoding="utf-8"))
        if record.get("tok"):
            report = Report.objects.get(legacy_id=record["id"])
            assert report.token == record["tok"]
    finished = old_report(source, 5001)
    found = verify.find(finished["tok"]) if finished.get("tok") else None
    restamped = old_report(source, 5003)
    assert verify.find(restamped["tok"]) is not None
    assert found is None or found.number == finished["number"]
    deleted = old_report(source, 5004)
    assert deleted["status"] == ReportStatus.DELETED
    assert verify.find(deleted["tok"]) is None


def test_a_waiting_reupload_keeps_serving_the_approved_version(
    source: Path, imported: ImportReport
) -> None:
    record = old_report(source, 5002)
    report = Report.objects.get(legacy_id=5002)
    assert report.status == ReportStatus.AWAITING_FINAL
    assert report.current_version is not None and report.current_version.number == 2
    assert report.served_version is not None and report.served_version.number == 1
    found = verify.find(record["tok"])
    assert found is not None
    assert found.file == report.served_version.stamped
    assert found.approved_on is not None


def test_versions_files_and_bin_are_imported(
    source: Path, imported: ImportReport
) -> None:
    binned = Report.objects.get(legacy_id=5008).versions.get(number=1)
    assert binned.is_deleted
    assert binned.original is not None
    assert default_storage.exists(binned.original.storage_key)
    restamped = Report.objects.get(legacy_id=5003).current_version
    assert restamped is not None
    assert restamped.old_stamped is not None
    assert restamped.stamped is not None
    assert restamped.old_stamped != restamped.stamped
    missing = Report.objects.get(legacy_id=5006)
    assert missing.current_version is not None
    assert missing.current_version.original is None
    assert "5006" in imported.warnings["file_file_missing"]


def test_history_and_notes_come_along(source: Path, imported: ImportReport) -> None:
    record = old_report(source, 5007)
    report = Report.objects.get(legacy_id=5007)
    history = list(
        report.entries.filter(kind=EntryKind.HISTORY).values_list("text", flat=True)
    )
    notes = list(
        report.entries.filter(kind=EntryKind.NOTE).values_list("text", flat=True)
    )
    assert history == [h["t"] for h in record["hist"]]
    assert notes == [n["t"] for n in record["notes"]]
    assert notes[0].startswith("سبب الرفض:")
    first = report.entries.filter(kind=EntryKind.HISTORY).first()
    assert first is not None and first.author == report.responsible


def test_approval_dates_of_crm_reports_come_from_their_history(
    source: Path, imported: ImportReport
) -> None:
    record = old_report(source, 5001)
    assert "confirmedAt" not in record
    report = Report.objects.get(legacy_id=5001)
    assert report.confirmed
    assert report.confirmed_at is not None


def test_the_old_audit_log_is_kept_as_events(
    source: Path, imported: ImportReport
) -> None:
    lines = (source / "audit.log").read_text(encoding="utf-8").splitlines()
    events = AuditEvent.objects.filter(action="legacy.audit_line").order_by("pk")
    assert events.count() == len(lines)
    first = events.first()
    assert first is not None
    assert first.meta["text"] == lines[0].split("\t")[2]


def test_a_second_run_changes_nothing(source: Path, imported: ImportReport) -> None:
    before = everything()

    again = run_import(source)

    assert everything() == before
    for kind, tally in again.counts.items():
        assert tally.created == 0, kind
        assert tally.updated == 0, kind
    assert again.counts["report"].unchanged == SMALL.reports
    assert again.files_stored == 0


def test_a_changed_old_record_is_updated_once(
    source: Path, imported: ImportReport
) -> None:
    record = old_report(source, 5005)
    record["number"] = "MGFD-99999"
    save_old_report(source, record)
    files_before = stored_count()

    again = run_import(source)

    assert again.counts["report"].updated == 1
    assert Report.objects.get(legacy_id=5005).number == "MGFD-99999"
    # The files did not change, so none is stored again.
    assert stored_count() == files_before


def test_records_worked_on_here_are_never_overwritten(
    source: Path, imported: ImportReport
) -> None:
    report = Report.objects.get(legacy_id=5005)
    actor = User.objects.get(username="admin")
    barcode.add_note(actor, report, "ملاحظة جديدة")
    customer = Customer.objects.get(legacy_barcode_id=4)
    master.update_customer(actor, customer, {"name": "اسم معدل"})
    person = User.objects.get(legacy_id=101)
    person.display_name = "اسم جديد"
    person.save()

    record = old_report(source, 5005)
    record["number"] = "MGFD-88888"
    save_old_report(source, record)
    customers = json.loads(
        (source / "bc" / "customers.json").read_text(encoding="utf-8")
    )
    customers["4"]["name"] = "عميل تجريبي آخر"
    (source / "bc" / "customers.json").write_text(
        json.dumps(customers, ensure_ascii=False), encoding="utf-8"
    )

    again = run_import(source)

    assert Report.objects.get(legacy_id=5005).number != "MGFD-88888"
    assert Customer.objects.get(legacy_barcode_id=4).name == "اسم معدل"
    assert User.objects.get(legacy_id=101).display_name == "اسم جديد"
    assert again.counts["report"].kept == 1
    assert again.counts["customer"].kept == 1
    assert again.counts["user"].kept == 1


def test_a_dry_run_writes_nothing(source: Path, tmp_path: Path) -> None:
    users_before = User.objects.count()

    result = run_import(source, dry_run=True)

    assert result.dry_run
    assert result.counts["report"].created == SMALL.reports
    assert result.files_stored > 0
    assert User.objects.count() == users_before
    assert not Report.objects.exists()
    assert not LegacyLink.objects.exists()
    assert not StoredFile.objects.exists()
    assert not Customer.objects.exists()
    assert not AuditEvent.objects.filter(action__startswith="legacy.").exists()
    assert default_storage.listdir("")[1] == []
    assert default_storage.listdir("") == ([], [])


def test_a_time_limit_stops_and_the_next_run_finishes(source: Path) -> None:
    first = run_import(source, max_seconds=0, batch_size=5)
    assert not first.complete

    second = run_import(source, batch_size=5)

    assert second.complete
    assert Report.objects.count() == SMALL.reports
    assert check(source).ok


def test_the_report_file_holds_no_personal_data(source: Path, tmp_path: Path) -> None:
    out_json, out_md = tmp_path / "import.json", tmp_path / "import.md"
    call_command("import_legacy", str(source), "--dry-run", "--report", str(out_json))
    call_command("import_legacy", str(source), "--report", str(out_md))

    data = json.loads(out_json.read_text(encoding="utf-8"))
    assert data["dry_run"] is True
    assert data["counts"]["report"]["created"] == SMALL.reports
    markdown = out_md.read_text(encoding="utf-8")
    assert "| report |" in markdown
    customers = old.records(old.read_json(source / "bc" / "customers.json", {}))
    for text in (out_json.read_text(encoding="utf-8"), markdown):
        assert "تجريبي" not in text
        for row in customers.values():
            assert row["mobile"] not in text
            if row["idn"]:
                assert row["idn"] not in text


def test_a_missing_folder_is_a_command_error(tmp_path: Path) -> None:
    with pytest.raises(CommandError):
        call_command("import_legacy", str(tmp_path / "nothing"))


# The check (P4-T04) ------------------------------------------------------------


def test_the_check_passes_after_the_import(
    source: Path, imported: ImportReport
) -> None:
    call_command("check_legacy_import", str(source))


def test_the_check_fails_on_a_changed_token(
    source: Path, imported: ImportReport
) -> None:
    record = old_report(source, 5003)
    Report.objects.filter(legacy_id=5003).update(token="f" * 20)

    with pytest.raises(CommandError):
        call_command("check_legacy_import", str(source))
    problems = check(source).problems
    assert any("5003" in p and "does not resolve" in p for p in problems)
    assert record["tok"] not in " ".join(problems)


def test_the_check_fails_on_missing_records_and_stamped_files(
    source: Path, imported: ImportReport, tmp_path: Path
) -> None:
    report = Report.objects.get(legacy_id=5003)
    assert report.served_version is not None and report.served_version.stamped
    default_storage.delete(report.served_version.stamped.storage_key)
    out = tmp_path / "check.json"

    with pytest.raises(CommandError):
        call_command("check_legacy_import", str(source), "--report", str(out))

    result = json.loads(out.read_text(encoding="utf-8"))
    assert result["ok"] is False
    assert any("missing from storage" in p for p in result["problems"])


def test_the_check_counts_an_import_that_did_not_run(source: Path) -> None:
    result = check(source)

    assert not result.ok
    assert result.counts["reports"] == {"old": SMALL.reports, "new": 0}
