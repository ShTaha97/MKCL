"""The migration check (spec §14 checklist item 7; P4-T04).

    manage.py check_legacy_import <dir>

Compares the old folder with what was imported: record counts, every
verification code that worked in the old system resolves through the verifier
service to the same report number, codes of deleted reports do not, and every
approved report has its stamped copy in storage. Problems name old ids only.
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from django.core.files.storage import default_storage

from apps.barcode.models import Report, ReportStatus, ReportType
from apps.master.models import Customer, EngineeringOffice, Project
from apps.verify import services as verify

from . import oldformat as old
from .models import LegacyLink


@dataclass
class CheckResult:
    counts: dict[str, dict[str, int]] = field(default_factory=dict)
    tokens_checked: int = 0
    approved_checked: int = 0
    problems: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.problems

    def as_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "counts": self.counts,
            "tokens_checked": self.tokens_checked,
            "approved_checked": self.approved_checked,
            "problems": self.problems,
        }


def check(root: Path) -> CheckResult:
    layout = old.Layout(root)
    result = CheckResult()
    _check_counts(layout, result)
    _check_tokens(layout, result)
    _check_approved(result)
    return result


def _count(result: CheckResult, kind: str, expected: int, found: int) -> None:
    result.counts[kind] = {"old": expected, "new": found}
    if expected != found:
        result.problems.append(f"{kind}: {expected} in the old data, {found} imported")


def _ids(rows: dict[str, dict[str, Any]]) -> set[int]:
    return {old.as_int(r.get("id"), old.as_int(k)) for k, r in rows.items()} - {0}


def _master_ids(layout: old.Layout, name: str) -> set[int]:
    deleted = old.read_json(layout.bc_file("deleted"), {})
    part = deleted.get(name, {}) if isinstance(deleted, dict) else {}
    live = old.records(old.read_json(layout.bc_file(name), {}))
    return _ids(live) | _ids(old.records(part))


def _report_records(layout: old.Layout) -> list[dict[str, Any]]:
    folder = layout.reports_dir
    found = []
    for path in sorted(folder.glob("*.json")) if folder.is_dir() else []:
        record = old.read_json(path, None)
        if isinstance(record, dict):
            record.setdefault("id", old.as_int(path.stem))
            found.append(record)
    return found


def _check_counts(layout: old.Layout, result: CheckResult) -> None:
    accounts = old.read_json(layout.users, {})
    keys = (
        {k.strip().lower() for k in accounts} if isinstance(accounts, dict) else set()
    )
    linked = set(
        LegacyLink.objects.filter(kind="user", key__in=keys).values_list(
            "key", flat=True
        )
    )
    _count(result, "accounts", len(keys), len(linked))

    type_ids = _ids(old.records(old.read_json(layout.bc_file("types"), {})))
    _count(
        result,
        "report_types",
        len(type_ids),
        ReportType.objects.filter(legacy_id__in=type_ids).count(),
    )
    for name, model, column in (
        ("offices", EngineeringOffice, "legacy_id"),
        ("customers", Customer, "legacy_barcode_id"),
        ("projects", Project, "legacy_barcode_id"),
    ):
        ids = _master_ids(layout, name)
        found = model.objects.filter(**{f"{column}__in": ids}).count()
        _count(result, name, len(ids), found)

    records = _report_records(layout)
    report_ids = {old.as_int(r.get("id")) for r in records}
    _count(
        result,
        "reports",
        len(report_ids),
        Report.objects.filter(legacy_id__in=report_ids).count(),
    )
    approved = {
        old.as_int(r.get("id"))
        for r in records
        if old.as_int(r.get("status")) == ReportStatus.FINISHED
    }
    _count(
        result,
        "approved_reports",
        len(approved),
        Report.objects.filter(
            legacy_id__in=approved, status=ReportStatus.FINISHED
        ).count(),
    )


def _check_tokens(layout: old.Layout, result: CheckResult) -> None:
    """Every code that opened a report in the old system opens the same one now."""
    records = {old.as_int(r.get("id")): r for r in _report_records(layout)}
    token_map = old.read_json(layout.bc_file("tok"), {})
    tokens: dict[str, int] = {}
    if isinstance(token_map, dict):
        tokens.update({t: old.as_int(i) for t, i in token_map.items()})
    for report_id, record in records.items():
        token = old.text(record.get("tok"))
        if token:
            tokens.setdefault(token, report_id)
    for token, report_id in sorted(tokens.items(), key=lambda item: item[1]):
        found_record = records.get(report_id)
        if not old.TOKEN.match(token) or found_record is None:
            continue
        record = found_record
        if old.text(record.get("tok")) != token:
            # tok.json names a code the report no longer carries: it was dead.
            continue
        result.tokens_checked += 1
        public = old.public_copy(record)
        works_in_old = public is not None and _old_file_exists(layout, public[0])
        found = verify.find(token)
        if works_in_old and found is None:
            result.problems.append(f"report {report_id}: its code does not resolve")
        elif (
            works_in_old
            and found is not None
            and found.number != old.text(record.get("number"))
        ):
            result.problems.append(f"report {report_id}: its code opens another report")
        elif not works_in_old and found is not None and public is None:
            result.problems.append(
                f"report {report_id}: its code resolves but the old system refused it"
            )


def _old_file_exists(layout: old.Layout, relative: str) -> bool:
    path = layout.stored(relative)
    return path is not None and path.is_file()


def _check_approved(result: CheckResult) -> None:
    """Every finished report has the stamped copy its QR opens, in storage."""
    finished = Report.objects.filter(status=ReportStatus.FINISHED).select_related(
        "served_version__stamped"
    )
    for report in finished.iterator():
        result.approved_checked += 1
        label = (
            f"report {report.legacy_id}" if report.legacy_id else f"report #{report.pk}"
        )
        version = report.served_version
        stamped = version.stamped if version is not None else None
        if stamped is None:
            result.problems.append(f"{label}: approved without a stamped copy")
        elif not default_storage.exists(stamped.storage_key):
            result.problems.append(f"{label}: the stamped copy is missing from storage")
