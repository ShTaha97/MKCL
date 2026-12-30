"""The old PHP system's data folder, as its code reads and writes it.

Field names only, learned from `inc/core.php`, `inc/barcode.php` and
`inc/import.php` (docs/rebuild/05 §2, A0 §3). Shared by the fake-data generator,
the importer and the check, so all three agree on one layout:

    users.json                    {username: account}
    audit.log                     "Y-m-d H:i:s<TAB>who<TAB>what" lines, Riyadh time
    bc/reports/<id>.json          one report
    bc/index.json                 {id: list row}
    bc/types.json, offices.json, customers.json, projects.json   {id: record}
    bc/deleted.json               {customers|offices|projects: {id: record}}
    bc/seq.json                   {report, project, customer, office}
    bc/tok.json                   {token: report id}
    bc/notif/<user>.json          [notification]
    bc/files/<id>/file/<name>     current original
    bc/files/<id>/qr/<name>       current stamped copy
    bc/files/<id>/v<n>/file|qr/<name>   previous version n
    bc/bin/<id>/v<n>/file|qr/<name>     deleted previous version (moved, kept)
    import/files/<id>/file|qr/<name>    files fetched from the CRM before that
"""

import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

RIYADH = ZoneInfo("Asia/Riyadh")
# A stored file path is servable only in this form (old `bc_path`).
FILE_PATH = re.compile(r"^(import|bc)/files/\d+/(v\d+/)?(file|qr)/[^/]+$")
TOKEN = re.compile(r"^[a-f0-9]{20}$")
AUDIT_LINE = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)\t([^\t]*)\t(.*)$")
EXEC_OLD_ID = 8  # `BC_EXEC_OID`: the executive director, a "final" user
EXEC_ROLE = "abdullah"  # a lab role that the old code treated as admin
BARCODE_ROLES = (0, 2, 3, 4, 5)


@dataclass(frozen=True)
class Layout:
    root: Path

    @property
    def users(self) -> Path:
        return self.root / "users.json"

    @property
    def audit_log(self) -> Path:
        return self.root / "audit.log"

    @property
    def bc(self) -> Path:
        return self.root / "bc"

    @property
    def reports_dir(self) -> Path:
        return self.bc / "reports"

    def bc_file(self, name: str) -> Path:
        return self.bc / f"{name}.json"

    def report_file(self, report_id: int) -> Path:
        return self.reports_dir / f"{report_id}.json"

    def stored(self, relative: str) -> Path | None:
        """The file a record's path names, or None for an unservable path."""
        if not FILE_PATH.match(relative or ""):
            return None
        return self.root / relative

    def binned(self, report_id: int, number: int, kind: str, relative: str) -> Path:
        """Where `vdel` moved a deleted version's file."""
        name = relative.rsplit("/", 1)[-1]
        return self.bc / "bin" / str(report_id) / f"v{number}" / kind / name


class OldDataError(Exception):
    """A file of the old folder cannot be read; the import stops."""


def read_json(path: Path, default: Any) -> Any:
    """A missing or empty file gives `default`; a damaged one raises."""
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return default
    if not raw.strip():
        return default
    try:
        return json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise OldDataError(f"{path.name} is not valid JSON") from error


def records(value: Any) -> dict[str, dict[str, Any]]:
    """`{id: record}` lists. PHP writes an empty one as `[]`."""
    if isinstance(value, dict):
        return {str(k): v for k, v in value.items() if isinstance(v, dict)}
    if isinstance(value, list):
        return {
            str(item.get("id")): item
            for item in value
            if isinstance(item, dict) and item.get("id") is not None
        }
    return {}


def parse_iso(value: Any) -> datetime | None:
    """`Y-m-d\\TH:i:s\\Z` (UTC) and the CRM's ISO variants; None if unusable."""
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip().replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def parse_audit_time(value: str) -> datetime:
    """audit.log times are the server's local time (Riyadh)."""
    return datetime.strptime(value, "%Y-%m-%d %H:%M:%S").replace(tzinfo=RIYADH)


def as_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def public_copy(report: dict[str, Any]) -> tuple[str, str] | None:
    """Old `bc_public`: the stamped copy the QR opens and its approval time.

    The current copy when finished; while a new version waits, the newest
    previous version that has one and was not deleted; nothing when deleted.
    """
    status = as_int(report.get("status"))
    if status == 5 and text(report.get("qr")):
        return text(report.get("qr")), text(report.get("confirmedAt"))
    if status == 6:
        return None
    for version in reversed(report.get("vers") or []):
        if (
            isinstance(version, dict)
            and text(version.get("qr"))
            and not version.get("gone")
        ):
            return text(version.get("qr")), text(version.get("confirmedAt"))
    return None
