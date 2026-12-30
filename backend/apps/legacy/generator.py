"""A fake old data folder for testing the importer (D-002; P4-T02).

Mirrors the layout in `oldformat` with invented records only: every name is
marked «تجريبي», phones and ID numbers are random, e-mails use example.test,
files are small generated PDFs. The same seed always gives the same folder.

It also plants the cases the importer must handle: a re-upload waiting for
approval (the QR keeps the previous copy), a deleted version moved to the bin,
an imported report restamped here, deleted master records still referenced,
a project whose customer is gone, a duplicate ID number, a missing file, an
e-mail account name and an account with no password yet.
"""

import hashlib
import io
import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, TypeVar

import bcrypt
from reportlab.pdfgen.canvas import Canvas

from .oldformat import EXEC_OLD_ID, EXEC_ROLE, RIYADH, Layout

# The password of every fake account that has one.
# The sign-in of every fake account that has one: test data, not a secret.
FAKE_LOGIN = "Fake-Legacy-Pass-1"
FAKE = "تجريبي"
START = datetime(2024, 1, 1, 8, 0, tzinfo=UTC)
TYPE_CODES = ("MGFD", "MGQO", "MGDL", "MGSL", "MGCN", "MGRK", "MGPL", "MGTS")
STATUS_WEIGHTS = {5: 50, 7: 10, 3: 10, 1: 8, 4: 6, 6: 6, 0: 5, 2: 5}
ST_NAMES = {
    0: "جديد",
    1: "قيد التنفيذ",
    2: "منجز",
    3: "تم رفع التقرير",
    4: "تم رفض التقرير",
    5: "منتهي",
    6: "تم حذفه",
    7: "بانتظار الموافقة النهائية",
}


T = TypeVar("T")


class Draws:
    """Repeatable choices from a seed (SHA-256 in counter mode).

    Test data only. Python's `random` would do the same, but the security lint
    rightly refuses it in application code.
    """

    def __init__(self, seed: int) -> None:
        self._seed = str(seed).encode()
        self._counter = 0

    def fraction(self) -> float:
        """A number in [0, 1)."""
        self._counter += 1
        digest = hashlib.sha256(self._seed + b":" + str(self._counter).encode())
        return int.from_bytes(digest.digest()[:7], "big") / float(1 << 56)

    def randint(self, low: int, high: int) -> int:
        return low + int(self.fraction() * (high - low + 1))

    def uniform(self, low: float, high: float) -> float:
        return low + (high - low) * self.fraction()

    def choice(self, items: Sequence[T]) -> T:
        return items[int(self.fraction() * len(items))]

    def choices(self, items: Sequence[T], weights: Sequence[int]) -> T:
        point = self.fraction() * sum(weights)
        for item, weight in zip(items, weights, strict=True):
            point -= weight
            if point < 0:
                return item
        return items[-1]

    def sample(self, items: Sequence[T], k: int) -> list[T]:
        pool = list(items)
        return [pool.pop(int(self.fraction() * len(pool))) for _ in range(k)]


@dataclass(frozen=True)
class Counts:
    users: int = 10
    types: int = 4
    offices: int = 6
    customers: int = 30
    projects: int = 45
    reports: int = 80


def make_fake_pdf(title: str, *, stamped: bool = False) -> bytes:
    """A small, real, one-page PDF; identical bytes for identical input."""
    buffer = io.BytesIO()
    canvas = Canvas(buffer, pagesize=(595, 842), invariant=True)
    canvas.drawString(72, 770, f"FAKE TEST REPORT - {title}")
    canvas.drawString(72, 750, "Generated test data. Not a real report.")
    if stamped:
        canvas.rect(500, 10, 85, 60)
        canvas.drawString(505, 40, "QR")
    canvas.showPage()
    canvas.save()
    return buffer.getvalue()


def _iso(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=1, sort_keys=True),
        encoding="utf-8",
    )


class _Builder:
    def __init__(self, out: Path, counts: Counts, seed: int) -> None:
        self.layout = Layout(out)
        self.counts = counts
        self.rng = Draws(seed)
        self.now = START
        # One hash for all: bcrypt is slow on purpose. PHP writes `$2y$`. The
        # salt comes from the seed, so the folder is the same every time.
        alphabet = "./ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
        chars = "".join(self.rng.choice(alphabet) for _ in range(21))
        salt = f"$2b$04${chars}{self.rng.choice('.Oeu')}".encode()
        hashed = bcrypt.hashpw(FAKE_LOGIN.encode(), salt).decode()
        self.hash = "$2y$" + hashed[4:]
        self.audit: list[str] = []
        self.tokens: dict[str, int] = {}

    # Small helpers ---------------------------------------------------------------

    def tick(self, hours: float = 6) -> datetime:
        self.now += timedelta(hours=self.rng.uniform(0.5, hours))
        return self.now

    def mobile(self) -> str:
        return "05" + "".join(self.rng.choice("0123456789") for _ in range(8))

    def id_number(self) -> str:
        return "1" + "".join(self.rng.choice("0123456789") for _ in range(9))

    def token(self) -> str:
        return "".join(self.rng.choice("0123456789abcdef") for _ in range(20))

    def put_pdf(self, relative: str, title: str, *, stamped: bool = False) -> None:
        path = self.layout.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(make_fake_pdf(title, stamped=stamped))

    def log(self, who: str, what: str) -> None:
        local = self.now.astimezone(RIYADH)
        self.audit.append(f"{local:%Y-%m-%d %H:%M:%S}\t{who}\t{what}")

    # Records ---------------------------------------------------------------------

    def users(self) -> dict[str, dict[str, Any]]:
        last = int(START.timestamp())
        accounts: dict[str, dict[str, Any]] = {
            "admin": {
                "name": f"المدير العام {FAKE}",
                "role": "gm",
                "admin": True,
                "hash": self.hash,
                "active": True,
                "must": False,
                "pv": 3,
                "last": last,
                "lab": True,
            },
            "abdullah": {
                "name": f"م. مدير تنفيذي {FAKE}",
                "role": EXEC_ROLE,
                "admin": False,
                "hash": self.hash,
                "active": True,
                "must": False,
                "pv": 1,
                "last": last,
            },
            "driller": {
                "name": f"حفار {FAKE}",
                "role": "driller",
                "admin": False,
                "hash": None,
                "active": False,
                "must": False,
                "pv": 0,
                "last": 0,
                "lab": True,
            },
        }
        for index in range(1, self.counts.users + 1):
            email = f"user{index}@example.test"
            account: dict[str, Any] = {
                "name": f"موظف {FAKE} {index}",
                "role": "bc",
                "admin": False,
                "hash": self.hash if index % 4 else None,
                "active": bool(index % 4),
                "must": index == 2,
                "pv": index % 3,
                "last": last + index * 3600 if index % 4 else 0,
                "lab": index % 5 == 0,
                "bcr": [4, 4, 4, 0, 2, 3, 5][index % 7],
                "oid": 100 + index,
                "email": email,
                "mobile": self.mobile(),
                "bcname": f"م. {FAKE} {index}",
            }
            if index % 6 == 0:
                account["bcfull"] = True
            accounts[email] = account
        # The executive director of the old system (old id 8).
        accounts["exec@example.test"] = {
            "name": f"م. الاعتماد {FAKE}",
            "role": "bc",
            "admin": False,
            "hash": self.hash,
            "active": True,
            "must": False,
            "pv": 2,
            "last": last,
            "lab": False,
            "bcr": 0,
            "oid": EXEC_OLD_ID,
            "email": "exec@example.test",
            "mobile": self.mobile(),
            "bcname": f"المدير التنفيذي {FAKE}",
        }
        return accounts

    def build(self) -> None:
        layout = self.layout
        accounts = self.users()
        _write_json(layout.users, accounts)
        members = [name for name, a in accounts.items() if "bcr" in a]
        engineers = [n for n in members if accounts[n]["bcr"] == 4] or members
        approvers = [n for n in members if accounts[n]["bcr"] in (0, 2, 5)] or members
        finals = ["admin", "exec@example.test"]

        types = {
            str(i): {
                "id": i,
                "name": f"تقرير {FAKE} {TYPE_CODES[(i - 1) % len(TYPE_CODES)]}",
                "code": TYPE_CODES[(i - 1) % len(TYPE_CODES)],
                "users": self.rng.sample(members, k=min(2, len(members))),
            }
            for i in range(1, self.counts.types + 1)
        }
        offices = {
            str(i): {"id": i, "name": f"مكتب هندسي {FAKE} {i}"}
            for i in range(1, self.counts.offices + 1)
        }
        customers: dict[str, dict[str, Any]] = {}
        for i in range(1, self.counts.customers + 1):
            customers[str(i)] = {
                "id": i,
                "name": f"عميل {FAKE} {i}",
                "mobile": self.mobile(),
                "email": f"customer{i}@example.test" if i % 3 == 0 else "",
                "idn": self.id_number() if i % 2 else "",
                "office": self.rng.randint(0, self.counts.offices),
                "created": _iso(self.tick()),
            }
        if self.counts.customers >= 4:
            # Two customers with one ID number: the old system allowed it.
            customers["3"]["idn"] = customers["1"]["idn"]
            # Edited in the old system after the CRM import.
            customers["2"]["local"] = True
        projects: dict[str, dict[str, Any]] = {}
        for i in range(1, self.counts.projects + 1):
            projects[str(i)] = {
                "id": i,
                "name": f"مشروع {FAKE} {i}",
                "hood": f"حي {FAKE} {self.rng.randint(1, 9)}",
                "land": str(self.rng.randint(1, 900)),
                "customer": self.rng.randint(1, max(1, self.counts.customers)),
                "created": _iso(self.tick()),
            }
        if projects:
            # Its customer no longer exists anywhere.
            projects[str(len(projects))]["customer"] = 99999

        deleted: dict[str, dict[str, Any]] = {
            "customers": {},
            "offices": {},
            "projects": {},
        }
        for kind, table in (
            ("customers", customers),
            ("offices", offices),
            ("projects", projects),
        ):
            if len(table) >= 3:
                key = str(len(table) - 1)
                record = table.pop(key)
                record["deletedBy"] = "admin"
                record["deletedAt"] = _iso(self.tick())
                deleted[kind][key] = record
                self.log("admin", f"bc {kind[:-1]} del {key}")

        reports, rows = self.reports(
            types, projects, customers, offices, engineers, approvers, finals
        )
        for report in reports:
            _write_json(layout.report_file(report["id"]), report)
        _write_json(layout.bc_file("index"), rows)
        _write_json(layout.bc_file("types"), types)
        _write_json(layout.bc_file("offices"), offices)
        _write_json(layout.bc_file("customers"), customers)
        _write_json(layout.bc_file("projects"), projects)
        _write_json(layout.bc_file("deleted"), deleted)
        _write_json(layout.bc_file("tok"), self.tokens)
        _write_json(
            layout.bc_file("seq"),
            {
                "report": max((r["id"] for r in reports), default=0),
                "project": self.counts.projects,
                "customer": self.counts.customers,
                "office": self.counts.offices,
            },
        )
        _write_json(layout.bc_file("verify_probe"), {"h": "2024-01-01 08", "n": {}})
        _write_json(layout.root / "storage.json", {"at": 0, "gb": 0.1})
        for name in engineers[:2]:
            box = name.replace("@", "_")
            _write_json(
                layout.bc / "notif" / f"{box}.json",
                [
                    {
                        "id": "0123456789ab",
                        "t": "تقرير جديد باسمك: TEST-1",
                        "rid": 0,
                        "at": _iso(START),
                        "read": False,
                    }
                ],
            )
        layout.audit_log.write_text("\n".join(self.audit) + "\n", encoding="utf-8")

    def reports(
        self,
        types: dict[str, dict[str, Any]],
        projects: dict[str, dict[str, Any]],
        customers: dict[str, dict[str, Any]],
        offices: dict[str, dict[str, Any]],
        engineers: list[str],
        approvers: list[str],
        finals: list[str],
    ) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
        statuses = list(STATUS_WEIGHTS)
        weights = list(STATUS_WEIGHTS.values())
        project_ids = [int(k) for k in projects] or [0]
        reports: list[dict[str, Any]] = []
        rows: dict[str, dict[str, Any]] = {}
        serial: dict[str, int] = {}
        for index in range(1, self.counts.reports + 1):
            report_id = 5000 + index
            type_id = self.rng.randint(1, max(1, len(types)))
            code = types[str(type_id)]["code"] if types else "MG"
            serial[code] = serial.get(code, 17000) + 1
            number = f"{code}-{serial[code]}"
            if index % 17 == 0:
                number = f"{code}-{serial[code]}/2"
            # Specific cases come first, so that any count above 8 has them all.
            status = {1: 5, 2: 7, 3: 5, 4: 6, 5: 5, 6: 3, 7: 4, 8: 5}.get(
                index, self.rng.choices(statuses, weights)
            )
            old = index % 2 == 1  # came from the CRM import
            project_id = self.rng.choice(project_ids)
            created = self.tick(12)
            user = self.rng.choice(engineers)
            approver = self.rng.choice(approvers)
            report: dict[str, Any] = {
                "id": report_id,
                "number": number,
                "type": type_id,
                "status": status,
                "project": project_id,
                "office": self.rng.randint(0, max(0, len(offices))),
                "user": user,
                "approver": approver,
                "by": user,
                "created": _iso(created),
                "confirmed": False,
                "confirmedBy": "",
                "file": "",
                "orig": "",
                "qr": "",
                "qrsz": 0,
                "qv": 0,
                "restamped": False,
                "hist": [{"at": _iso(created), "by": user, "t": "تم إنشاء التقرير."}],
                "notes": [],
                "vers": [],
            }
            if old:
                report["old"] = True
            if index % 11 == 0:
                report["touched"] = True
            base = "import" if old else "bc"
            safe = number.replace("/", "_")
            has_file = status in (2, 3, 4, 5, 6, 7) or (status == 0 and old)
            if has_file:
                report["file"] = f"{base}/files/{report_id}/file/{safe}.pdf"
                report["orig"] = f"{safe}.pdf" if index % 5 else f"تقرير {safe}.pdf"
                if index != 6:  # case: the file is missing from the folder
                    self.put_pdf(report["file"], number)
                report["hist"].append(
                    {"at": _iso(self.tick()), "by": user, "t": "تم رفع ملف التقرير."}
                )
            if status == 4:
                report["notes"].append(
                    {
                        "at": _iso(self.tick()),
                        "by": approver,
                        "t": f"سبب الرفض: ملاحظة {FAKE}",
                    }
                )
            if status in (5, 6) or (status == 7 and index % 2 == 0):
                self.approve(report, base, safe, finals, index)
            if status == 7 and report["confirmed"]:
                self.reupload(report, user, safe)
            if index == 8 and report["vers"] == []:
                self.deleted_version(report, user, safe, finals)
            if status == 5 and old and index % 3 == 0:
                # Restamped here: the CRM copy stays as `qr_old`.
                report["qr_old"] = report["qr"]
                report["qr"] = f"bc/files/{report_id}/qr/confirmed-{safe}.pdf"
                self.put_pdf(report["qr"], number, stamped=True)
                report["restamped"] = True
                report["qv"] = 2
                report["qrsz"] = 45
                if "tok" not in report:
                    report["tok"] = self.token()
                    self.tokens[report["tok"]] = report_id
            if status == 6:
                report["hist"].append(
                    {"at": _iso(self.tick()), "by": "admin", "t": "تم حذف التقرير."}
                )
            if index % 4 == 0:
                report["notes"].append(
                    {"at": _iso(self.tick()), "by": user, "t": f"ملاحظة {FAKE}"}
                )
            self.log(user, f"bc add {report_id} {number}")
            reports.append(report)
            rows[str(report_id)] = self.row(report, projects, customers, offices)
        return reports, rows

    def approve(
        self,
        report: dict[str, Any],
        base: str,
        safe: str,
        finals: list[str],
        index: int,
    ) -> None:
        if not report["file"]:
            return
        report_id = report["id"]
        at = self.tick()
        report["confirmed"] = True
        report["confirmedBy"] = self.rng.choice(finals)
        if base == "bc":
            report["confirmedAt"] = _iso(at)
            report["qr"] = f"bc/files/{report_id}/qr/confirmed-{safe}.pdf"
            report["restamped"] = True
            report["qv"] = 2
            report["qrsz"] = 45
        else:
            report["qr"] = f"import/files/{report_id}/qr/{safe}.pdf"
        self.put_pdf(report["qr"], report["number"], stamped=True)
        report["hist"].append(
            {
                "at": _iso(at),
                "by": report["confirmedBy"],
                "t": "تمت الموافقة النهائية وإنهاء التقرير.",
            }
        )
        if base == "bc" or index % 2 == 0:
            token = self.token()
            report["tok"] = token
            self.tokens[token] = report_id

    def reupload(self, report: dict[str, Any], user: str, safe: str) -> None:
        """Status 7 after a re-upload: the approved copy becomes version 1."""
        report_id = report["id"]
        version: dict[str, Any] = {
            "n": 1,
            "orig": report["orig"],
            "by": user,
            "at": _iso(self.tick()),
            "confirmedAt": report.get("confirmedAt", ""),
            "confirmedBy": report["confirmedBy"],
            "file": f"bc/files/{report_id}/v1/file/{safe}.pdf",
            "qr": f"bc/files/{report_id}/v1/qr/confirmed-{safe}.pdf",
        }
        self.put_pdf(version["file"], report["number"])
        self.put_pdf(version["qr"], report["number"], stamped=True)
        report["vers"] = [version]
        report["file"] = f"bc/files/{report_id}/file/{safe}-new.pdf"
        report["orig"] = f"{safe}-new.pdf"
        self.put_pdf(report["file"], report["number"] + " new")
        report["qr"] = ""
        report["confirmed"] = False
        report["confirmedBy"] = ""
        report.pop("confirmedAt", None)
        report["hist"].append(
            {
                "at": version["at"],
                "by": user,
                "t": "تم حفظ النسخة السابقة رقم 1 ورفع نسخة جديدة من التقرير.",
            }
        )

    def deleted_version(
        self, report: dict[str, Any], user: str, safe: str, finals: list[str]
    ) -> None:
        """A replaced, never approved version that was deleted later (in the bin)."""
        report_id = report["id"]
        version: dict[str, Any] = {
            "n": 1,
            "orig": f"{safe}-draft.pdf",
            "by": user,
            "at": _iso(self.tick()),
            "confirmedAt": "",
            "confirmedBy": "",
            "file": f"bc/files/{report_id}/v1/file/{safe}-draft.pdf",
            "qr": "",
            "gone": True,
            "goneBy": finals[0],
            "goneAt": _iso(self.tick()),
        }
        bin_file = self.layout.binned(report_id, 1, "file", version["file"])
        bin_file.parent.mkdir(parents=True, exist_ok=True)
        bin_file.write_bytes(make_fake_pdf(report["number"] + " draft"))
        report["vers"] = [version]
        report["hist"].append(
            {
                "at": version["goneAt"],
                "by": finals[0],
                "t": "تم حذف النسخة السابقة رقم 1.",
            }
        )

    def row(
        self,
        report: dict[str, Any],
        projects: dict[str, dict[str, Any]],
        customers: dict[str, dict[str, Any]],
        offices: dict[str, dict[str, Any]],
    ) -> dict[str, Any]:
        project = projects.get(str(report["project"]), {})
        customer = customers.get(str(project.get("customer")), {})
        office = offices.get(str(report["office"]), {})
        return {
            "id": report["id"],
            "n": report["number"],
            "t": report["type"],
            "s": report["status"],
            "p": report["project"],
            "pn": project.get("name", ""),
            "cn": customer.get("name", ""),
            "cm": customer.get("mobile", ""),
            "o": office.get("name", ""),
            "u": report["user"],
            "a": report["approver"],
            "b": report["by"],
            "at": report["created"],
            "f": bool(report["file"]),
            "q": bool(report["qr"]),
            "cf": report["confirmed"],
            "rs": report["confirmed"]
            and (not report.get("old") or report["restamped"]),
            "qz": report["qrsz"],
            "qv": report["qv"],
        }


def generate(out: Path, *, counts: Counts | None = None, seed: int = 1) -> Path:
    """Writes the fake folder into `out`, which must be missing or empty."""
    if out.exists() and any(out.iterdir()):
        raise FileExistsError(f"{out} is not empty")
    out.mkdir(parents=True, exist_ok=True)
    _Builder(out, counts or Counts(), seed).build()
    return out
