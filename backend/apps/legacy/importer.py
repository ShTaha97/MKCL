"""Imports the old PHP system's data folder (D-002, D-012, D-042; P4-T03).

    manage.py import_legacy <dir> [--dry-run] [--report <file>]

Order: accounts, report types, offices, customers, projects, reports (with their
versions, files, tokens, history and notes), then the old audit log.

- **Idempotent.** Every imported record is linked to its old key in `LegacyLink`.
  A re-run updates by that link and never creates a second copy.
- **Changes made here win.** A report with `touched` is never overwritten. Other
  records are compared with what the importer last wrote: when they differ, they
  were edited here and are kept as they are ("kept").
- **Resumable.** Work is committed in batches. With `--max-seconds` the run stops
  between batches and the next run continues: records whose old source has not
  changed since they were imported are skipped quickly ("unchanged").
- **Dry run.** Everything runs inside one transaction that is rolled back, and no
  file is stored. The report still says what would happen.
- **Private.** The report holds counts, codes and old ids, never names, phones,
  ID numbers or tokens.
"""

import hashlib
import json
import re
import time
import uuid
from collections import defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from django.core.exceptions import ValidationError
from django.core.validators import EmailValidator
from django.db import IntegrityError, transaction
from django.db.models import QuerySet
from django.utils import timezone

from apps.access.models import Role, RoleAssignment
from apps.accounts.hashers import BCRYPT_HASH, wrap_legacy_hash
from apps.accounts.models import User, username_validator
from apps.barcode.models import (
    NUMBER_PATTERN,
    EntryKind,
    Report,
    ReportEntry,
    ReportStatus,
    ReportType,
    ReportVersion,
)
from apps.core import audit
from apps.core.files import HEAD_BYTES, clean_name, detect_content_type, save_file
from apps.core.models import AuditEvent, FileKind, StoredFile
from apps.core.text import to_latin_digits
from apps.master.models import Customer, EngineeringOffice, Project, id_number_hash
from apps.master.services import _insert_with_code

from . import oldformat as old
from .models import LegacyLink

KINDS = ("user", "type", "office", "customer", "project", "report", "audit_log")
MISSING_CUSTOMER_KEY = "missing-customer"
MISSING_CUSTOMER_NAME = "عميل غير معروف (من النظام القديم)"
APPROVAL_TEXT = "تمت الموافقة النهائية وإنهاء التقرير."
WARNING_KEYS_KEPT = 200
_ID_DIGITS = re.compile(r"[0-9]{5,20}")
_USERNAME_CHARS = re.compile(r"[^a-z0-9_.-]+")
_email = EmailValidator()


class _Rollback(Exception):
    """Ends a dry run: everything it wrote is undone."""


class _OutOfTime(Exception):
    """`--max-seconds` is used up; the next run continues."""


@dataclass
class Tally:
    created: int = 0
    updated: int = 0
    unchanged: int = 0
    kept: int = 0
    skipped: int = 0

    def as_dict(self) -> dict[str, int]:
        return dict(vars(self))


@dataclass
class ImportReport:
    source: str
    dry_run: bool
    complete: bool = True
    counts: dict[str, Tally] = field(
        default_factory=lambda: {kind: Tally() for kind in KINDS}
    )
    # code -> old keys (capped), and the full count per code.
    warnings: dict[str, list[str]] = field(default_factory=lambda: defaultdict(list))
    warning_totals: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    files_stored: int = 0
    seconds: float = 0.0

    def warn(self, code: str, key: object = "") -> None:
        self.warning_totals[code] += 1
        if key != "" and len(self.warnings[code]) < WARNING_KEYS_KEPT:
            self.warnings[code].append(str(key))

    def as_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "dry_run": self.dry_run,
            "complete": self.complete,
            "seconds": round(self.seconds, 1),
            "files_stored": self.files_stored,
            "counts": {kind: tally.as_dict() for kind, tally in self.counts.items()},
            "warnings": {
                code: {"count": total, "keys": self.warnings.get(code, [])}
                for code, total in sorted(self.warning_totals.items())
            },
        }

    def as_markdown(self) -> str:
        data = self.as_dict()
        lines = [
            "# Old system import",
            "",
            f"- Dry run: {'yes' if self.dry_run else 'no'}",
            f"- Complete: {'yes' if self.complete else 'no, run again to continue'}",
            f"- Files stored: {self.files_stored}",
            f"- Seconds: {data['seconds']}",
            "",
            "| Kind | Created | Updated | Unchanged | Kept (changed here) | Skipped |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
        for kind, tally in self.counts.items():
            lines.append(
                f"| {kind} | {tally.created} | {tally.updated} | {tally.unchanged} "
                f"| {tally.kept} | {tally.skipped} |"
            )
        lines += ["", "## Warnings", ""]
        if not self.warning_totals:
            lines.append("None.")
        for code, info in data["warnings"].items():
            keys = ", ".join(info["keys"])
            lines.append(
                f"- `{code}`: {info['count']}" + (f" (old ids: {keys})" if keys else "")
            )
        return "\n".join(lines) + "\n"

    def write(self, path: Path) -> None:
        if path.suffix.lower() == ".md":
            path.write_text(self.as_markdown(), encoding="utf-8")
        else:
            path.write_text(
                json.dumps(self.as_dict(), indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )


def run_import(
    root: Path,
    *,
    dry_run: bool = False,
    batch_size: int = 100,
    max_seconds: float | None = None,
) -> ImportReport:
    return Importer(
        root, dry_run=dry_run, batch_size=batch_size, max_seconds=max_seconds
    ).run()


class Importer:
    def __init__(
        self,
        root: Path,
        *,
        dry_run: bool = False,
        batch_size: int = 100,
        max_seconds: float | None = None,
    ) -> None:
        self.layout = old.Layout(root)
        self.dry_run = dry_run
        self.batch_size = max(1, batch_size)
        self.max_seconds = max_seconds
        self.report = ImportReport(source=root.name, dry_run=dry_run)
        self.started = time.monotonic()
        self.users: dict[str, User] = {}
        self.types: dict[int, ReportType] = {}
        self.offices: dict[int, EngineeringOffice] = {}
        self.customers: dict[int, Customer] = {}
        self.projects: dict[int, Project] = {}
        self.roles: dict[str, Role] = {}

    # The run ----------------------------------------------------------------------

    def run(self) -> ImportReport:
        if not self.layout.root.is_dir():
            raise old.OldDataError(f"{self.layout.root} is not a folder")
        try:
            if self.dry_run:
                with transaction.atomic():
                    self._phases()
                    raise _Rollback
            else:
                self._phases()
        except _Rollback:
            pass
        except _OutOfTime:
            self.report.complete = False
        self.report.seconds = time.monotonic() - self.started
        if not self.dry_run:
            audit.record(
                "legacy.import.finished",
                meta={
                    "complete": self.report.complete,
                    "counts": {k: t.as_dict() for k, t in self.report.counts.items()},
                    "warnings": dict(self.report.warning_totals),
                },
            )
        return self.report

    def _phases(self) -> None:
        self.roles = {
            role.legacy_key: role for role in Role.objects.exclude(legacy_key="")
        }
        self._import_users()
        self._import_types()
        self._import_offices()
        self._import_customers()
        self._import_projects()
        self._import_reports()
        self._import_audit_log()

    def _check_time(self) -> None:
        if (
            self.max_seconds is not None
            and time.monotonic() - self.started > self.max_seconds
        ):
            raise _OutOfTime

    def _batches(self, items: list[Any]) -> Iterator[list[Any]]:
        for start in range(0, len(items), self.batch_size):
            self._check_time()
            yield items[start : start + self.batch_size]

    def _tally(self, kind: str) -> Tally:
        return self.report.counts[kind]

    # The ledger ---------------------------------------------------------------------

    @staticmethod
    def _links(kind: str) -> dict[str, LegacyLink]:
        return {link.key: link for link in LegacyLink.objects.filter(kind=kind)}

    @staticmethod
    def _link(
        kind: str, key: str, obj_id: object, written: dict[str, Any], source: str = ""
    ) -> None:
        LegacyLink.objects.update_or_create(
            kind=kind,
            key=key,
            defaults={
                "object_id": str(obj_id),
                "written": written,
                "source_hash": source,
                "imported_at": timezone.now(),
            },
        )

    def _upsert(
        self,
        kind: str,
        key: str,
        link: LegacyLink | None,
        existing: Any,
        wanted: dict[str, Any],
        snapshot: Any,
        write: Any,
    ) -> Any:
        """The common rule: create, update when still as imported, else keep.

        `snapshot(obj)` gives what the importer controls; `write(obj | None)`
        saves `wanted` and returns the object.
        """
        tally = self._tally(kind)
        if existing is None:
            obj = write(None)
            self._link(kind, key, obj.pk, snapshot(obj))
            tally.created += 1
            return obj
        current = snapshot(existing)
        if link is None or current != link.written:
            # Not imported by us, or changed here since: never overwritten.
            if link is None:
                self._link(kind, key, existing.pk, {"adopted": True})
            tally.kept += 1
            return existing
        if current == wanted:
            tally.unchanged += 1
            return existing
        obj = write(existing)
        self._link(kind, key, obj.pk, snapshot(obj))
        tally.updated += 1
        return obj

    # Accounts (D-042) ---------------------------------------------------------------

    def _import_users(self) -> None:
        accounts = old.read_json(self.layout.users, {})
        if not isinstance(accounts, dict):
            raise old.OldDataError("users.json is not an object")
        links = self._links("user")
        for old_name in sorted(accounts):
            account = accounts[old_name]
            key = old_name.strip().lower()
            if not key or not isinstance(account, dict):
                self._tally("user").skipped += 1
                self.report.warn("account_unreadable", key)
                continue
            with transaction.atomic():
                user = self._import_user(key, account, links.get(key))
            if user is not None:
                self.users[key] = user
        # Accounts imported in an earlier run but no longer in the file.
        for key, link in links.items():
            if key not in self.users and link.object_id:
                found = User.objects.filter(pk=link.object_id).first()
                if found is not None:
                    self.users[key] = found

    def _role_keys(self, account: dict[str, Any]) -> list[str]:
        keys = []
        if "bcr" in account:
            bcr = old.as_int(account.get("bcr"), -1)
            if bcr in old.BARCODE_ROLES:
                keys.append(f"bcr:{bcr}")
        if account.get("bcfull"):
            keys.append("bcfull")
        if old.as_int(account.get("oid"), -1) == old.EXEC_OLD_ID:
            keys.append("final")
        if account.get("lab"):
            keys.append("lab")
        return sorted(keys)

    def _user_wanted(self, key: str, account: dict[str, Any]) -> dict[str, Any]:
        email = old.text(account.get("email")).lower() or (key if "@" in key else "")
        try:
            _email(email)
        except ValidationError:
            email = ""
        legacy_id = old.as_int(account.get("oid"), 0) or None
        return {
            "display_name": old.text(account.get("name"))[:150],
            "barcode_display_name": old.text(account.get("bcname"))[:150],
            "email": email,
            "mobile": to_latin_digits(old.text(account.get("mobile")))[:32],
            "is_active": bool(account.get("active")),
            "must_change_password": bool(account.get("must")),
            "password_version": max(0, old.as_int(account.get("pv"))),
            "legacy_id": legacy_id,
            # Old `admin`, and the role the old code treated as admin (D-042).
            "is_superuser": bool(account.get("admin"))
            or old.text(account.get("role")) == old.EXEC_ROLE,
            "roles": self._role_keys(account),
            "hash": account.get("hash") if isinstance(account.get("hash"), str) else "",
        }

    @staticmethod
    def _hash_digest(raw: str) -> str:
        """The ledger keeps a digest of the password hash, not the hash."""
        return hashlib.sha256(raw.encode()).hexdigest() if raw else ""

    def _user_snapshot(self, user: User) -> dict[str, Any]:
        legacy_roles = sorted(
            user.roles.exclude(legacy_key="").values_list("legacy_key", flat=True)
        )
        password = user.password
        prefix = "bcrypt_php$"
        return {
            "display_name": user.display_name,
            "barcode_display_name": user.barcode_display_name,
            "email": user.email,
            "mobile": user.mobile,
            "is_active": user.is_active,
            "must_change_password": user.must_change_password,
            "password_version": user.password_version,
            "legacy_id": user.legacy_id,
            "is_superuser": user.is_superuser,
            "roles": legacy_roles,
            # A password set or upgraded here no longer matches: kept.
            "hash": self._hash_digest(password[len(prefix) :])
            if password.startswith(prefix)
            else ("" if not user.has_usable_password() else "changed"),
        }

    def _import_user(
        self, key: str, account: dict[str, Any], link: LegacyLink | None
    ) -> User | None:
        wanted = self._user_wanted(key, account)
        if wanted["hash"] and not BCRYPT_HASH.fullmatch(wanted["hash"]):
            self.report.warn("password_hash_unusable", key)
            wanted["hash"] = ""
        raw_hash = wanted["hash"]
        wanted["hash"] = self._hash_digest(raw_hash)
        existing: User | None = None
        if link is not None:
            existing = User.objects.filter(pk=link.object_id).first()
        if existing is None:
            existing = self._same_account(key, wanted)
            if existing is not None:
                self.report.warn("account_exists_not_changed", key)
        for role_key in wanted["roles"]:
            if role_key not in self.roles:
                self.report.warn("role_missing", role_key)
        if wanted["email"] and (
            _others(User.objects.filter(email=wanted["email"]), existing).exists()
        ):
            self.report.warn("email_taken", key)
            wanted["email"] = ""
        if wanted["legacy_id"] and (
            _others(
                User.objects.filter(legacy_id=wanted["legacy_id"]), existing
            ).exists()
        ):
            self.report.warn("old_user_id_taken", key)
            wanted["legacy_id"] = None

        def write(user: User | None) -> User:
            if user is None:
                user = User(username=self._new_username(key))
                user.date_joined = timezone.now()
                last = old.as_int(account.get("last"))
                if last > 0:
                    user.last_login = datetime.fromtimestamp(last, tz=old.RIYADH)
            for name in (
                "display_name",
                "barcode_display_name",
                "email",
                "mobile",
                "is_active",
                "must_change_password",
                "password_version",
                "legacy_id",
                "is_superuser",
            ):
                setattr(user, name, wanted[name])
            user.is_staff = wanted["is_superuser"]
            if raw_hash:
                user.password = wrap_legacy_hash(raw_hash)
            else:
                user.set_unusable_password()
            user.save()
            held = set(
                RoleAssignment.objects.filter(user=user)
                .exclude(role__legacy_key="")
                .values_list("role__legacy_key", flat=True)
            )
            want = {k for k in wanted["roles"] if k in self.roles}
            RoleAssignment.objects.filter(
                user=user, role__legacy_key__in=held - want
            ).delete()
            for role_key in sorted(want - held):
                RoleAssignment.objects.create(user=user, role=self.roles[role_key])
            return user

        # Roles the database lacks cannot be compared; leave them out of both.
        wanted["roles"] = [k for k in wanted["roles"] if k in self.roles]
        result: User = self._upsert(
            "user", key, link, existing, wanted, self._user_snapshot, write
        )
        return result

    @staticmethod
    def _same_account(key: str, wanted: dict[str, Any]) -> User | None:
        """An account made here that is clearly the same person: never changed."""
        if "@" not in key:
            found = User.objects.filter(username=key).first()
            if found is not None:
                return found
        if wanted["email"]:
            return User.objects.filter(email=wanted["email"]).first()
        return None

    @staticmethod
    def _new_username(key: str) -> str:
        """The old name when it is a valid username, else one made from the e-mail."""
        try:
            username_validator(key)
            if not User.objects.filter(username=key).exists():
                return key
        except ValidationError:
            pass
        base = _USERNAME_CHARS.sub("", key.split("@", 1)[0].lower())
        if not base or not base[0].isalpha():
            base = f"u{base}"
        if len(base) < 3:
            base = (base + "user")[:3]
        base = base[:27]
        candidate, number = base, 1
        while User.objects.filter(username=candidate).exists():
            number += 1
            candidate = f"{base}-{number}"
        return candidate

    def _user(self, name: object, key: object, field_name: str) -> User | None:
        value = old.text(name).lower()
        if not value:
            return None
        user = self.users.get(value)
        if user is None:
            self.report.warn(f"unknown_{field_name}", key)
        return user

    # Report types --------------------------------------------------------------------

    def _import_types(self) -> None:
        rows = old.records(old.read_json(self.layout.bc_file("types"), {}))
        links = self._links("type")
        for type_id, row in sorted(rows.items(), key=lambda item: old.as_int(item[0])):
            legacy_id = old.as_int(row.get("id"), old.as_int(type_id))
            if legacy_id <= 0:
                self._tally("type").skipped += 1
                self.report.warn("type_unreadable", type_id)
                continue
            responsible = []
            for name in row.get("users") or []:
                user = self.users.get(old.text(name).lower())
                if user is not None:
                    responsible.append(user.pk)
            wanted = {
                "name": old.text(row.get("name"))[:200] or f"نوع {legacy_id}",
                "code": old.text(row.get("code"))[:20],
                "is_archived": False,
                "responsible_users": sorted(responsible),
            }
            with transaction.atomic():
                self.types[legacy_id] = self._save_type(
                    legacy_id, wanted, links.get(str(legacy_id))
                )
        for type_obj in ReportType.objects.exclude(legacy_id=None):
            self.types.setdefault(int(type_obj.legacy_id or 0), type_obj)

    def _save_type(
        self, legacy_id: int, wanted: dict[str, Any], link: LegacyLink | None
    ) -> ReportType:
        def snapshot(obj: ReportType) -> dict[str, Any]:
            return {
                "name": obj.name,
                "code": obj.code,
                "is_archived": obj.is_archived,
                "responsible_users": sorted(
                    obj.responsible_users.values_list("pk", flat=True)
                ),
            }

        def write(obj: ReportType | None) -> ReportType:
            obj = obj or ReportType(legacy_id=legacy_id)
            obj.name, obj.code = wanted["name"], wanted["code"]
            obj.is_archived = wanted["is_archived"]
            obj.save()
            obj.responsible_users.set(wanted["responsible_users"])
            return obj

        existing = ReportType.objects.filter(legacy_id=legacy_id).first()
        result: ReportType = self._upsert(
            "type", str(legacy_id), link, existing, wanted, snapshot, write
        )
        return result

    def _type_for(self, type_id: int, key: object) -> ReportType:
        found = self.types.get(type_id)
        if found is None:
            self.report.warn("type_missing", key)
            wanted = {
                "name": f"نوع غير معروف {type_id}",
                "code": "",
                "is_archived": False,
                "responsible_users": [],
            }
            found = self._save_type(type_id, wanted, None)
            self.types[type_id] = found
        return found

    # Master data (D-012) ------------------------------------------------------------

    def _master_rows(self, name: str) -> list[tuple[int, dict[str, Any], bool]]:
        """(old id, record, deleted) for the live list and its `deleted.json` part."""
        live = old.records(old.read_json(self.layout.bc_file(name), {}))
        deleted_all = old.read_json(self.layout.bc_file("deleted"), {})
        deleted = old.records(
            deleted_all.get(name, {}) if isinstance(deleted_all, dict) else {}
        )
        rows: dict[int, tuple[int, dict[str, Any], bool]] = {}
        for is_deleted, table in ((True, deleted), (False, live)):
            for key, row in table.items():
                legacy_id = old.as_int(row.get("id"), old.as_int(key))
                if legacy_id > 0:
                    rows[legacy_id] = (legacy_id, row, is_deleted)
                else:
                    self._tally(name[:-1]).skipped += 1
                    self.report.warn(f"{name[:-1]}_unreadable", key)
        return [rows[k] for k in sorted(rows)]

    def _import_offices(self) -> None:
        links = self._links("office")
        for batch in self._batches(self._master_rows("offices")):
            with transaction.atomic():
                for legacy_id, row, is_deleted in batch:
                    wanted = {
                        "name": old.text(row.get("name"))[:200] or f"مكتب {legacy_id}",
                        "is_archived": is_deleted,
                    }

                    def write(
                        obj: EngineeringOffice | None,
                        legacy_id: int = legacy_id,
                        wanted: dict[str, Any] = wanted,
                    ) -> EngineeringOffice:
                        obj = obj or EngineeringOffice(legacy_id=legacy_id)
                        obj.name = wanted["name"]
                        obj.is_archived = wanted["is_archived"]
                        obj.save()
                        return obj

                    existing = EngineeringOffice.objects.filter(
                        legacy_id=legacy_id
                    ).first()
                    self.offices[legacy_id] = self._upsert(
                        "office",
                        str(legacy_id),
                        links.get(str(legacy_id)),
                        existing,
                        wanted,
                        _office_snapshot,
                        write,
                    )
        for office in EngineeringOffice.objects.exclude(legacy_id=None):
            self.offices.setdefault(int(office.legacy_id or 0), office)

    def _import_customers(self) -> None:
        links = self._links("customer")
        for batch in self._batches(self._master_rows("customers")):
            with transaction.atomic():
                for legacy_id, row, is_deleted in batch:
                    self.customers[legacy_id] = self._import_customer(
                        legacy_id, row, is_deleted, links.get(str(legacy_id))
                    )
        for customer in Customer.objects.exclude(legacy_barcode_id=None):
            self.customers.setdefault(int(customer.legacy_barcode_id or 0), customer)

    def _import_customer(
        self,
        legacy_id: int,
        row: dict[str, Any],
        is_deleted: bool,
        link: LegacyLink | None,
    ) -> Customer:
        office_id = old.as_int(row.get("office"))
        office = self.offices.get(office_id) if office_id else None
        if office_id and office is None:
            self.report.warn("customer_office_missing", legacy_id)
        email = old.text(row.get("email")).lower()[:254]
        try:
            _email(email)
        except ValidationError:
            email = ""
        digits = re.sub(r"[\s\-]+", "", to_latin_digits(old.text(row.get("idn"))))
        if digits and not _ID_DIGITS.fullmatch(digits):
            self.report.warn("customer_id_number_invalid", legacy_id)
            digits = ""
        existing = Customer.objects.filter(legacy_barcode_id=legacy_id).first()
        id_hash = id_number_hash(digits) if digits else ""
        if (
            id_hash
            and _others(Customer.objects.filter(id_hash=id_hash), existing).exists()
        ):
            # D-085: the first one keeps it; this one is imported without it.
            self.report.warn("customer_id_number_duplicate", legacy_id)
            digits, id_hash = "", ""
        wanted: dict[str, Any] = {
            "name": old.text(row.get("name"))[:200] or f"عميل {legacy_id}",
            "mobile": to_latin_digits(old.text(row.get("mobile")))[:32],
            "email": email,
            "usual_office": office.pk if office else None,
            "id_hash": id_hash,
            "is_archived": is_deleted,
        }

        def write(obj: Customer | None) -> Customer:
            new = obj is None
            obj = obj or Customer(legacy_barcode_id=legacy_id)
            obj.name, obj.mobile, obj.email = (
                wanted["name"],
                wanted["mobile"],
                wanted["email"],
            )
            obj.usual_office_id = wanted["usual_office"]
            obj.is_archived = wanted["is_archived"]
            if obj.id_hash != wanted["id_hash"]:
                obj.set_id_number(digits)
            if new:
                _insert_with_code(obj, digits)
                created = old.parse_iso(row.get("created"))
                if created:
                    Customer.objects.filter(pk=obj.pk).update(created_at=created)
            else:
                obj.save()
            return obj

        result: Customer = self._upsert(
            "customer",
            str(legacy_id),
            link,
            existing,
            wanted,
            _customer_snapshot,
            write,
        )
        return result

    def _missing_customer(self) -> Customer:
        link = LegacyLink.objects.filter(
            kind="customer", key=MISSING_CUSTOMER_KEY
        ).first()
        if link is not None:
            found: Customer | None = Customer.objects.filter(pk=link.object_id).first()
            if found is not None:
                return found
        customer = Customer(name=MISSING_CUSTOMER_NAME, is_archived=True)
        _insert_with_code(customer, "")
        self._link("customer", MISSING_CUSTOMER_KEY, customer.pk, {"placeholder": True})
        return customer

    def _import_projects(self) -> None:
        links = self._links("project")
        for batch in self._batches(self._master_rows("projects")):
            with transaction.atomic():
                for legacy_id, row, is_deleted in batch:
                    self.projects[legacy_id] = self._import_project(
                        legacy_id, row, is_deleted, links.get(str(legacy_id))
                    )
        for project in Project.objects.exclude(legacy_barcode_id=None):
            self.projects.setdefault(int(project.legacy_barcode_id or 0), project)

    def _import_project(
        self,
        legacy_id: int,
        row: dict[str, Any],
        is_deleted: bool,
        link: LegacyLink | None,
    ) -> Project:
        customer = self.customers.get(old.as_int(row.get("customer")))
        if customer is None:
            self.report.warn("project_customer_missing", legacy_id)
            customer = self._missing_customer()
        wanted: dict[str, Any] = {
            "name": old.text(row.get("name"))[:200] or f"مشروع {legacy_id}",
            "customer": customer.pk,
            "district": old.text(row.get("hood"))[:100],
            # A plot number without a plan: kept as text, never a Plot (D-086, D-132).
            "land_number": old.text(row.get("land"))[:50],
            "is_archived": is_deleted,
        }

        def write(obj: Project | None) -> Project:
            new = obj is None
            obj = obj or Project(legacy_barcode_id=legacy_id)
            obj.name = wanted["name"]
            obj.customer_id = wanted["customer"]
            obj.district = wanted["district"]
            obj.land_number = wanted["land_number"]
            obj.is_archived = wanted["is_archived"]
            obj.save()
            created = old.parse_iso(row.get("created"))
            if new and created:
                Project.objects.filter(pk=obj.pk).update(created_at=created)
            return obj

        existing = Project.objects.filter(legacy_barcode_id=legacy_id).first()
        result: Project = self._upsert(
            "project", str(legacy_id), link, existing, wanted, _project_snapshot, write
        )
        return result

    # Reports ---------------------------------------------------------------------

    def _import_reports(self) -> None:
        folder = self.layout.reports_dir
        paths = (
            sorted(
                (p for p in folder.glob("*.json") if p.stem.isdigit()),
                key=lambda p: int(p.stem),
            )
            if folder.is_dir()
            else []
        )
        links = self._links("report")
        for batch in self._batches(paths):
            with transaction.atomic():
                for path in batch:
                    self._import_report_file(path, links)

    def _import_report_file(self, path: Path, links: dict[str, LegacyLink]) -> None:
        tally = self._tally("report")
        raw = path.read_bytes()
        source = hashlib.sha256(raw).hexdigest()
        try:
            record = json.loads(raw)
        except (UnicodeDecodeError, json.JSONDecodeError):
            record = None
        if not isinstance(record, dict):
            tally.skipped += 1
            self.report.warn("report_unreadable", path.stem)
            return
        legacy_id = old.as_int(record.get("id"), int(path.stem))
        key = str(legacy_id)
        existing = Report.objects.filter(legacy_id=legacy_id).first()
        if existing is not None and existing.touched:
            tally.kept += 1
            return
        link = links.get(key)
        if existing is not None and link is not None and link.source_hash == source:
            tally.unchanged += 1
            return
        try:
            with transaction.atomic():
                self._write_report(legacy_id, record, existing)
                self._link(
                    "report",
                    key,
                    Report.objects.get(legacy_id=legacy_id).pk,
                    {},
                    source,
                )
        except _SkipReport as skip:
            tally.skipped += 1
            self.report.warn(skip.code, legacy_id)
            # A placeholder type made for it was rolled back with it.
            self.types = {
                k: v
                for k, v in self.types.items()
                if ReportType.objects.filter(pk=v.pk).exists()
            }
            return
        if existing is None:
            tally.created += 1
        else:
            tally.updated += 1

    def _write_report(
        self, legacy_id: int, record: dict[str, Any], existing: Report | None
    ) -> None:
        number = old.text(record.get("number"))
        if not number or len(number) > 40:
            raise _SkipReport("report_number_unusable")
        if not NUMBER_PATTERN.fullmatch(number):
            self.report.warn("report_number_unusual", legacy_id)
        status = old.as_int(record.get("status"), -1)
        if status not in ReportStatus.values:
            raise _SkipReport("report_status_unknown")
        report_type = self._type_for(old.as_int(record.get("type")), legacy_id)
        project_id = old.as_int(record.get("project"))
        project = self.projects.get(project_id) if project_id else None
        if project_id and project is None:
            self.report.warn("report_project_missing", legacy_id)
        office_id = old.as_int(record.get("office"))
        office = self.offices.get(office_id) if office_id else None
        if office_id and office is None:
            self.report.warn("report_office_missing", legacy_id)
        created = old.parse_iso(record.get("created"))
        if created is None:
            self.report.warn("report_created_missing", legacy_id)
            created = timezone.now()
        confirmed = bool(record.get("confirmed"))
        confirmed_at = old.parse_iso(record.get("confirmedAt"))
        if confirmed and confirmed_at is None:
            confirmed_at = _approval_time(record.get("hist"))
        token = old.text(record.get("tok"))
        if token and not old.TOKEN.match(token):
            self.report.warn("report_token_unusable", legacy_id)
            token = ""
        if (
            token
            and Report.objects.filter(token=token).exclude(legacy_id=legacy_id).exists()
        ):
            self.report.warn("report_token_taken", legacy_id)
            token = ""

        report = existing or Report(legacy_id=legacy_id)
        report.number = number
        report.type = report_type
        report.status = status
        report.project = project
        report.office = office
        report.responsible = self._user(record.get("user"), legacy_id, "responsible")
        report.approver = self._user(record.get("approver"), legacy_id, "approver")
        report.created_by = self._user(record.get("by"), legacy_id, "creator")
        report.created_at = created
        report.confirmed = confirmed
        report.confirmed_by = (
            self.users.get(old.text(record.get("confirmedBy")).lower())
            if confirmed
            else None
        )
        report.confirmed_at = confirmed_at if confirmed else None
        if token:
            report.token = token
        report.stamp_version = max(0, old.as_int(record.get("qv")))
        report.restamped = bool(record.get("restamped"))
        report.old = True
        report.touched = False
        report.current_version = None
        report.served_version = None
        try:
            with transaction.atomic():
                report.save()
        except IntegrityError as error:
            raise _SkipReport("report_number_taken") from error

        versions = self._write_versions(report, record, legacy_id)
        current, by_path = versions
        public = old.public_copy(record)
        served = by_path.get(public[0]) if public else None
        if public and served is None:
            self.report.warn("report_approved_copy_missing", legacy_id)
        report.current_version = current
        report.served_version = served
        report.save(update_fields=["current_version", "served_version"])
        self._write_entries(report, record, legacy_id)

    def _write_versions(
        self, report: Report, record: dict[str, Any], legacy_id: int
    ) -> tuple[ReportVersion | None, dict[str, ReportVersion]]:
        """Previous versions (`vers`), then the current file as the newest one."""
        existing = {v.number: v for v in report.versions.all()}
        by_path: dict[str, ReportVersion] = {}
        numbers: set[int] = set()
        previous = [v for v in record.get("vers") or [] if isinstance(v, dict)]
        for index, item in enumerate(previous, start=1):
            number = old.as_int(item.get("n"), index) or index
            if number in numbers:
                number = max(numbers) + 1
            numbers.add(number)
            gone = bool(item.get("gone"))
            values: dict[str, Any] = {
                "original_name": old.text(item.get("orig"))[:255],
                "uploaded_at": old.parse_iso(item.get("at")) or report.created_at,
                "confirmed_at": old.parse_iso(item.get("confirmedAt")),
                "confirmed_by": self.users.get(
                    old.text(item.get("confirmedBy")).lower()
                ),
                "is_deleted": gone,
                "deleted_by": self.users.get(old.text(item.get("goneBy")).lower())
                if gone
                else None,
                "deleted_at": old.parse_iso(item.get("goneAt")) if gone else None,
                "stamp_size": None,
            }
            version = self._save_version(
                report, existing.get(number), number, values, item, legacy_id, gone
            )
            for path_key in ("qr",):
                path = old.text(item.get(path_key))
                if path:
                    by_path[path] = version
        current: ReportVersion | None = None
        if old.text(record.get("file")) or old.text(record.get("qr")):
            number = max(numbers, default=0) + 1
            confirmed = bool(record.get("confirmed"))
            values = {
                "original_name": old.text(record.get("orig"))[:255],
                "uploaded_at": report.created_at,
                "confirmed_at": report.confirmed_at if confirmed else None,
                "confirmed_by": report.confirmed_by if confirmed else None,
                "is_deleted": False,
                "deleted_by": None,
                "deleted_at": None,
                "stamp_size": old.as_int(record.get("qrsz")) or None,
            }
            current = self._save_version(
                report, existing.get(number), number, values, record, legacy_id, False
            )
            path = old.text(record.get("qr"))
            if path:
                by_path[path] = current
            numbers.add(number)
        extra = set(existing) - numbers
        if extra:
            self.report.warn("report_versions_not_in_old_data", legacy_id)
        return current, by_path

    def _save_version(
        self,
        report: Report,
        version: ReportVersion | None,
        number: int,
        values: dict[str, Any],
        item: dict[str, Any],
        legacy_id: int,
        gone: bool,
    ) -> ReportVersion:
        version = version or ReportVersion(report=report, number=number)
        for name, value in values.items():
            setattr(version, name, value)
        for field_name, path_key, kind in (
            ("original", "file", "file"),
            ("stamped", "qr", "qr"),
            ("old_stamped", "qr_old", "qr"),
        ):
            relative = old.text(item.get(path_key))
            if not relative:
                setattr(version, field_name, None)
                continue
            path = self.layout.stored(relative)
            if path is not None and gone and not path.is_file():
                path = self.layout.binned(legacy_id, number, kind, relative)
            stored = self._store(path, getattr(version, field_name), legacy_id, kind)
            setattr(version, field_name, stored)
        version.save()
        return version

    def _store(
        self,
        path: Path | None,
        current: StoredFile | None,
        legacy_id: int,
        kind: str,
    ) -> StoredFile | None:
        """The file as a private stored file; the same bytes are never stored twice."""
        if path is None or not path.is_file():
            self.report.warn(f"{kind}_file_missing", legacy_id)
            return None
        digest = hashlib.sha256()
        size = 0
        with path.open("rb") as handle:
            head = handle.read(HEAD_BYTES)
            handle.seek(0)
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
                size += len(chunk)
        sha256 = digest.hexdigest()
        if current is not None and current.sha256 == sha256:
            return current
        content_type = detect_content_type(head, FileKind.PDF)
        if content_type is None:
            self.report.warn(f"{kind}_file_not_pdf", legacy_id)
            return None
        name = clean_name(path.name) or "report.pdf"
        self.report.files_stored += 1
        if self.dry_run:
            return StoredFile.objects.create(
                storage_key=f"dry-run/{uuid.uuid4()}",
                name=name,
                size=size,
                sha256=sha256,
                content_type=content_type,
                kind=FileKind.PDF,
            )
        with path.open("rb") as handle:
            return save_file(
                handle,
                name=name,
                size=size,
                sha256=sha256,
                content_type=content_type,
                kind=FileKind.PDF,
                user=None,
            )

    def _write_entries(
        self, report: Report, record: dict[str, Any], legacy_id: int
    ) -> None:
        """History and notes, rewritten whole: the report is still as imported."""
        report.entries.all().delete()
        entries = []
        for kind, items in (
            (EntryKind.HISTORY, record.get("hist")),
            (EntryKind.NOTE, record.get("notes")),
        ):
            for item in items or []:
                if not isinstance(item, dict) or not old.text(item.get("t")):
                    continue
                by = old.text(item.get("by"))
                author = self.users.get(by.lower())
                entries.append(
                    ReportEntry(
                        report=report,
                        kind=kind,
                        text=old.text(item.get("t"))[:5000],
                        at=old.parse_iso(item.get("at")) or report.created_at,
                        author=author,
                        author_label=(author.get_full_name() if author else by)[:150],
                    )
                )
        ReportEntry.objects.bulk_create(entries)

    # The old audit log ---------------------------------------------------------------

    def _import_audit_log(self) -> None:
        tally = self._tally("audit_log")
        path = self.layout.audit_log
        if not path.is_file():
            return
        self._check_time()
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        link = LegacyLink.objects.filter(kind="audit_log", key="audit.log").first()
        done = 0
        if link is not None:
            done = int(link.written.get("lines", 0))
            prefix = _lines_hash(lines[:done])
            if done > len(lines) or prefix != link.written.get("prefix"):
                self.report.warn("audit_log_changed_not_imported", "audit.log")
                tally.skipped += len(lines)
                return
        tally.unchanged += done
        events = []
        for line in lines[done:]:
            match = old.AUDIT_LINE.match(line)
            if not match:
                tally.skipped += 1
                self.report.warn("audit_line_unreadable")
                continue
            at, who, what = match.groups()
            user = self.users.get(who.strip().lower())
            events.append(
                AuditEvent(
                    at=old.parse_audit_time(at),
                    action="legacy.audit_line",
                    actor_id=user.pk if user else None,
                    actor_label=who[:150],
                    meta={"text": what[:1000], "source": "old audit.log"},
                )
            )
        with transaction.atomic():
            AuditEvent.objects.bulk_create(events, batch_size=1000)
            self._link(
                "audit_log",
                "audit.log",
                "",
                {"lines": len(lines), "prefix": _lines_hash(lines)},
            )
        tally.created += len(events)


class _SkipReport(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _others(found: "QuerySet[Any]", existing: Any) -> "QuerySet[Any]":
    """`found` without the record being imported, when there is one."""
    return found.exclude(pk=existing.pk) if existing is not None else found


def _approval_time(history: object) -> datetime | None:
    """The CRM's reports have no `confirmedAt`: the last approval line's time."""
    found = None
    for item in history if isinstance(history, list) else []:
        if isinstance(item, dict) and old.text(item.get("t")) == APPROVAL_TEXT:
            found = old.parse_iso(item.get("at")) or found
    return found


def _lines_hash(lines: Iterable[str]) -> str:
    digest = hashlib.sha256()
    for line in lines:
        digest.update(line.encode())
        digest.update(b"\n")
    return digest.hexdigest()


def _office_snapshot(obj: EngineeringOffice) -> dict[str, Any]:
    return {"name": obj.name, "is_archived": obj.is_archived}


def _customer_snapshot(obj: Customer) -> dict[str, Any]:
    return {
        "name": obj.name,
        "mobile": obj.mobile,
        "email": obj.email,
        "usual_office": obj.usual_office_id,
        "id_hash": obj.id_hash,
        "is_archived": obj.is_archived,
    }


def _project_snapshot(obj: Project) -> dict[str, Any]:
    return {
        "name": obj.name,
        "customer": obj.customer_id,
        "district": obj.district,
        "land_number": obj.land_number,
        "is_archived": obj.is_archived,
    }
