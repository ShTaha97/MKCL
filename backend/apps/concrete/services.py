"""Concrete pours, from the request to the C39 report (Phase 11; D-146, D-147).

request → distribute → execute (batches, site photos; cast date) → assign the
receiver → deliver to the lab → code (or non-conformity and its fix) → tank →
per age: extract (on its crush date, or opened early) → crush → report draft →
review → final. Results lock once the report is sent; «إرجاع للتعديل» unlocks
them (D-147 #3). Every step is audited and raises the old typed tasks.
Technician steps carry a client UUID, so a resent copy changes nothing.
"""

import datetime
import uuid
from collections.abc import Callable, Mapping, Sequence
from decimal import Decimal, InvalidOperation
from typing import Any

from django.db import transaction
from django.db.models import QuerySet
from django.http import HttpRequest
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied
from rest_framework.request import Request

from apps.access.checks import codes_for
from apps.accounts.models import User
from apps.core import audit, counters, idempotency, trial
from apps.core.models import FileKind, StoredFile
from apps.core.text import to_latin_digits
from apps.lab import labsettings
from apps.lab import services as lab

from . import rules
from .errors import (
    AgeNotCrushed,
    AgeNotDue,
    AgeNotExtracted,
    ReportWrongStatus,
    ResultsLocked,
    WrongState,
    field_error,
)
from .models import (
    AgeReport,
    Path,
    PhotoStage,
    Pour,
    PourLoad,
    PourPhoto,
    ReportStatus,
    Specimen,
    State,
    Submission,
)

HttpLike = HttpRequest | Request | None

MANAGE = "lab.concrete.manage"
POUR = "lab.concrete.pour"
RECEIVE = "lab.concrete.receive"
CODE = "lab.concrete.code"
STORE = "lab.concrete.store"
CRUSH = "lab.concrete.crush"
FINAL = "lab.final_approve"
READERS = (MANAGE, POUR, RECEIVE, CODE, STORE, CRUSH, FINAL)

# Typed tasks (D-123); texts follow the old ones (doc90 §4.2).
DISTRIBUTE_TASK = "concrete.distribute"
EXECUTE_TASK = "concrete.execute"
RECEIVER_TASK = "concrete.assign_receiver"
DELIVER_TASK = "concrete.deliver"
CODE_TASK = "concrete.code"
NC_TASK = "concrete.nonconformity"
TANK_TASK = "concrete.tank"
EXTRACT_TASK = "concrete.extract"
CRUSH_TASK = "concrete.crush"
REVIEW_TASK = "concrete.review"
FINAL_TASK = "concrete.final_approval"
TASK_KINDS = (
    DISTRIBUTE_TASK,
    EXECUTE_TASK,
    RECEIVER_TASK,
    DELIVER_TASK,
    CODE_TASK,
    NC_TASK,
    TANK_TASK,
    EXTRACT_TASK,
    CRUSH_TASK,
    REVIEW_TASK,
    FINAL_TASK,
)

LOAD_FIELDS = (
    "mixer",
    "ticket",
    "qty",
    "dispatch",
    "arrival",
    "start",
    "end",
    "ambient_temp",
    "concrete_temp",
    "slump",
    "air",
    "unit_weight",
    "cylinders",
)
REQUEST_FIELDS = (
    "project_text",
    "consultant",
    "address",
    "pour_location",
    "sta",
    "cement_type",
    "strength",
    "cement_content",
    "batching_plant",
)
CRUSH_PHOTOS = (PhotoStage.MACHINE, PhotoStage.WEIGHT, PhotoStage.SIZE)
MAX_SPECIMENS = 60


# Small helpers ------------------------------------------------------------------------


def who(user: User | None) -> str:
    if user is None:
        return "النظام"
    return user.display_name or user.username


def _today() -> datetime.date:
    return timezone.localdate()


def _lock(pour: Pour, *states: str) -> Pour:
    locked = Pour.objects.select_for_update().get(pk=pour.pk)
    if states and locked.state not in states:
        raise WrongState()
    return locked


def _title(pour: Pour) -> str:
    return pour.project_text or (pour.project.name if pour.project else "") or "صبّة"


def _task(
    kind: str,
    text: str,
    pour: Pour,
    stage: str,
    *,
    actor: User | None,
    audience: str = "",
    assignee: User | None = None,
    due: datetime.date | None = None,
) -> None:
    lab.open_task(
        kind,
        text[:500],
        assignee=assignee,
        audience=audience,
        link=pour,
        stage=stage,
        due=due or _today(),
        from_user=actor,
    )


def _snapshot(pour: Pour) -> dict[str, Any]:
    return {"state": pour.state, "ref": pour.ref, "code": pour.code}


def _image(actor: User, stored: StoredFile) -> StoredFile:
    if stored.kind != FileKind.IMAGE or stored.created_by_id != actor.pk:
        raise field_error("photos", "file_not_usable", "Upload a photo first.")
    return stored


def _photos(
    actor: User,
    pour: Pour,
    stage: str,
    files: Sequence[StoredFile],
    *,
    age: int | None = None,
    specimen: Specimen | None = None,
) -> list[PourPhoto]:
    if not files:
        raise field_error("photos", "pour_photo_missing", "Add a photo.")
    return [
        PourPhoto.objects.create(
            pour=pour,
            stage=stage,
            age=age,
            specimen=specimen,
            file=_image(actor, stored),
            created_by=actor,
        )
        for stored in files
    ]


def _once(
    pour: Pour,
    step: str,
    actor: User,
    client_uuid: uuid.UUID | None,
    states: Sequence[str],
    run: Callable[[Pour], Any],
) -> Pour:
    """Runs a technician step once per client UUID (D-022).

    The pour's row lock is taken first, so a resent copy waits for the first
    one and then finds its submission.
    """
    locked = _lock(pour)
    if (
        client_uuid is not None
        and Submission.objects.filter(client_uuid=client_uuid).exists()
    ):
        return locked
    if states and locked.state not in states:
        raise WrongState()
    run(locked)
    Submission.objects.create(pour=locked, step=step, client_uuid=client_uuid, by=actor)
    return locked


def _holder(user_id: int | None, code: str, field: str) -> User:
    user = User.objects.filter(pk=user_id, is_active=True).first() if user_id else None
    if user is None or code not in codes_for(user):
        raise field_error(
            field, "pour_person_invalid", "Choose a person with the role."
        )
    return user


def people(code: str) -> list[User]:
    """The active people holding `code` (for the distribution pickers)."""
    return [
        user
        for user in User.objects.filter(is_active=True).order_by("display_name", "pk")
        if code in codes_for(user)
    ]


def may_read(user: User) -> bool:
    return not codes_for(user).isdisjoint(READERS)


# The request --------------------------------------------------------------------------


def _ref(is_trial: bool) -> str:
    if is_trial:
        return trial.trial_number("TEST")
    return f"P-{_today().year}-{counters.allocate('POUR'):04d}"


@transaction.atomic
def create(
    actor: User,
    data: Mapping[str, Any],
    *,
    client_uuid: uuid.UUID | None = None,
    request: HttpLike = None,
) -> tuple[Pour, bool]:
    """A new pour request, numbered now. Resending the UUID returns the first."""

    def make() -> Pour:
        return _create(actor, data, client_uuid, request)

    return idempotency.create_once(Pour, client_uuid, make)


def _create(
    actor: User,
    data: Mapping[str, Any],
    client_uuid: uuid.UUID | None,
    request: HttpLike,
) -> Pour:
    is_trial = bool(data.get("is_trial", False))
    pour = Pour(
        customer=data["customer"],
        project=data.get("project"),
        appointment=data.get("appointment"),
        shape=data.get("shape") or "cylinder",
        drawing=data.get("drawing"),
        is_trial=is_trial,
        client_uuid=client_uuid,
        created_by=actor,
    )
    for name in REQUEST_FIELDS:
        setattr(pour, name, str(data.get(name) or "").strip())
    if not pour.project_text and pour.project is not None:
        pour.project_text = pour.project.name
    pour.ref = _ref(is_trial)
    pour.save()
    audit.record(
        "concrete.pour.created",
        actor=actor,
        request=request,
        target=pour,
        after={**_snapshot(pour), "is_trial": is_trial},
    )
    _task(
        DISTRIBUTE_TASK,
        f"توزيع واعتماد موعد صبّة — {_title(pour)} ({pour.customer.code})",
        pour,
        "distribute",
        actor=actor,
        audience=MANAGE,
    )
    return pour


@transaction.atomic
def distribute(
    actor: User,
    pour: Pour,
    *,
    technician: int | None,
    approved_appointment: datetime.datetime | None,
    planned_count: int,
    request: HttpLike = None,
) -> Pour:
    """«توزيع واعتماد الموعد»: the pour technician, the date, the specimens."""
    pour = _lock(pour, State.NEW, State.DISTRIBUTED)
    tech = _holder(technician, POUR, "technician")
    if not 1 <= planned_count <= MAX_SPECIMENS:
        raise field_error("planned_count", "pour_count_invalid", "1 to 60.")
    pour.pour_tech = tech
    pour.approved_appointment = approved_appointment or pour.appointment
    pour.planned_count = planned_count
    pour.distributed_at = timezone.now()
    pour.state = State.DISTRIBUTED
    pour.save()
    lab.close_tasks_for(pour, "distribute")
    lab.close_tasks_for(pour, "execute")
    when = (
        timezone.localtime(pour.approved_appointment).strftime("%Y-%m-%d %H:%M")
        if pour.approved_appointment
        else "—"
    )
    _task(
        EXECUTE_TASK,
        f"تنفيذ صبّة — {_title(pour)} ({pour.ref}) — الموعد {when}",
        pour,
        "execute",
        actor=actor,
        assignee=tech,
    )
    audit.record(
        "concrete.pour.distributed",
        actor=actor,
        request=request,
        target=pour,
        after={"technician": tech.pk, "planned_count": planned_count},
    )
    return pour


@transaction.atomic
def execute(
    actor: User,
    pour: Pour,
    loads: Sequence[Mapping[str, Any]],
    photos: Sequence[StoredFile],
    *,
    client_uuid: uuid.UUID | None = None,
    request: HttpLike = None,
) -> Pour:
    """«إنهاء الصب»: the batches and site photos; the cast date is today."""

    def run(locked: Pour) -> None:
        if sum(_int(str(row.get("cylinders") or "")) for row in loads) <= 0:
            raise field_error(
                "loads", "pour_cylinders_missing", "Record the cylinders taken."
            )
        _photos(actor, locked, PhotoStage.SITE, photos)
        locked.loads.all().delete()
        for order, row in enumerate(loads):
            PourLoad.objects.create(
                pour=locked,
                order=order,
                **{
                    name: to_latin_digits(str(row.get(name) or "")).strip()[:50]
                    for name in LOAD_FIELDS
                },
            )
        locked.cast_date = _today()
        locked.executed_at = timezone.now()
        locked.executed_by = actor
        locked.state = State.EXECUTED
        locked.save()
        lab.close_tasks_for(locked, "execute")
        _task(
            RECEIVER_TASK,
            f"توزيع استلام عينات صبّة (تمّ الصب) — {_title(locked)} ({locked.ref})",
            locked,
            "receiver",
            actor=actor,
            audience=MANAGE,
            due=_today() + datetime.timedelta(days=1),
        )
        audit.record(
            "concrete.pour.executed",
            actor=actor,
            request=request,
            target=locked,
            after={
                "loads": len(loads),
                "cast_date": locked.cast_date.isoformat(),
                "cylinders": cylinders_of(locked),
            },
        )

    return _once(pour, "execute", actor, client_uuid, (State.DISTRIBUTED,), run)


def _int(raw: str) -> int:
    try:
        return int(raw.strip() or 0)
    except ValueError:
        return 0


def cylinders_of(pour: Pour) -> int:
    return rules.cylinders(
        list(pour.loads.values_list("cylinders", flat=True)), pour.planned_count
    )


@transaction.atomic
def assign_receiver(
    actor: User, pour: Pour, receiver: int | None, *, request: HttpLike = None
) -> Pour:
    pour = _lock(pour, State.EXECUTED, State.ASSIGNED)
    person = _holder(receiver, RECEIVE, "receiver")
    pour.receiver = person
    pour.state = State.ASSIGNED
    pour.save()
    lab.close_tasks_for(pour, "receiver")
    lab.close_tasks_for(pour, "deliver")
    _task(
        DELIVER_TASK,
        "استلام عينات الخرسانة من الموقع وتسليمها للمختبر — "
        f"{_title(pour)} ({pour.ref})",
        pour,
        "deliver",
        actor=actor,
        assignee=person,
    )
    audit.record(
        "concrete.receiver.assigned",
        actor=actor,
        request=request,
        target=pour,
        after={"receiver": person.pk},
    )
    return pour


@transaction.atomic
def deliver(
    actor: User,
    pour: Pour,
    photos: Sequence[StoredFile],
    *,
    client_uuid: uuid.UUID | None = None,
    request: HttpLike = None,
) -> Pour:
    """«توثيق التسليم للمختبر» with a photo."""

    def run(locked: Pour) -> None:
        _photos(actor, locked, PhotoStage.RECEIVE, photos)
        locked.received_at = timezone.now()
        locked.received_by = actor
        locked.state = State.DELIVERED
        locked.save()
        lab.close_tasks_for(locked, "deliver")
        _task(
            CODE_TASK,
            f"مطابقة عينات الصبّة واعتماد التكويد — {_title(locked)} ({locked.ref})",
            locked,
            "code",
            actor=actor,
            audience=CODE,
        )
        audit.record(
            "concrete.pour.delivered", actor=actor, request=request, target=locked
        )

    return _once(pour, "deliver", actor, client_uuid, (State.ASSIGNED,), run)


def _pour_code(is_trial: bool) -> str:
    if is_trial:
        return trial.trial_number("TEST")
    return counters.year_code("CN", counters.allocate("SAMPLE:CN"))


@transaction.atomic
def code(
    actor: User,
    pour: Pour,
    *,
    count: int | None,
    path: str,
    labels_match: bool,
    intact: bool,
    photos: Sequence[StoredFile],
    client_uuid: uuid.UUID | None = None,
    request: HttpLike = None,
) -> Pour:
    """«اعتماد التكويد»: the code, specimens S1..Sn and the per-age tasks."""

    def run(locked: Pour) -> None:
        if not (labels_match and intact):
            raise field_error(
                "checks", "pour_checks_missing", "Confirm both checks first."
            )
        n = count or cylinders_of(locked)
        if not 1 <= n <= MAX_SPECIMENS:
            raise field_error("count", "pour_count_invalid", "1 to 60.")
        _photos(actor, locked, PhotoStage.CODE, photos)
        cast = locked.cast_date or _today()
        locked.code = _pour_code(locked.is_trial)
        locked.path = path or Path.CURE_CRUSH
        locked.received_count = n
        locked.coded_at = timezone.now()
        locked.coded_by = actor
        locked.state = State.CODED
        locked.save()
        for index in range(1, n + 1):
            age = rules.age_of(index)
            Specimen.objects.create(
                pour=locked,
                index=index,
                sid=f"S{index}",
                code=f"{locked.code}-S{index}",
                age=age,
                crush_date=rules.crush_date(cast, age),
            )
        lab.close_tasks_for(locked, "code")
        _task(
            TANK_TASK,
            f"تخزين عينات الصبّة بالحوض وتوثيقها بالصور — {locked.code} — "
            f"{_title(locked)}",
            locked,
            "tank",
            actor=actor,
            audience=STORE,
        )
        for age in sorted({rules.age_of(i) for i in range(1, n + 1)}):
            day = rules.crush_date(cast, age)
            AgeReport.objects.create(pour=locked, age=age, crush_date=day)
            _task(
                EXTRACT_TASK,
                f"إخراج عينات {age} يوم من الحوض وتصويرها — {locked.code}",
                locked,
                f"extract-{age}",
                actor=actor,
                audience=STORE,
                due=day,
            )
            _task(
                CRUSH_TASK,
                f"تكسير عينات {age} يوم وتصويرها وتعبئة النتائج — {locked.code}",
                locked,
                f"crush-{age}",
                actor=actor,
                audience=CRUSH,
                due=day,
            )
        audit.record(
            "concrete.pour.coded",
            actor=actor,
            request=request,
            target=locked,
            after={"code": locked.code, "count": n, "path": locked.path},
        )

    return _once(pour, "code", actor, client_uuid, (State.DELIVERED,), run)


@transaction.atomic
def nonconformity(
    actor: User, pour: Pour, reason: str, *, request: HttpLike = None
) -> Pour:
    pour = _lock(pour, State.DELIVERED)
    reason = reason.strip()[:500]
    if not reason:
        raise field_error("reason", "pour_reason_required", "Write the reason.")
    pour.state = State.NONCONFORMING
    pour.nc_reason = reason
    pour.nc_at = timezone.now()
    pour.nc_by = actor
    pour.save()
    lab.close_tasks_for(pour, "code")
    _task(
        NC_TASK,
        "عدم مطابقة في عينات صبّة — إبلاغ العميل وتوثيق القرار — "
        f"{_title(pour)} ({pour.ref})",
        pour,
        "nc",
        actor=actor,
        audience=MANAGE,
    )
    audit.record(
        "concrete.nc.recorded",
        actor=actor,
        request=request,
        target=pour,
        meta={"reason": reason},
    )
    return pour


@transaction.atomic
def fix_nonconformity(
    actor: User, pour: Pour, decision: str, *, request: HttpLike = None
) -> Pour:
    pour = _lock(pour, State.NONCONFORMING)
    decision = decision.strip()[:500]
    if not decision:
        raise field_error("decision", "pour_reason_required", "Write the decision.")
    pour.state = State.DELIVERED
    pour.nc_fix = decision
    pour.nc_fixed_at = timezone.now()
    pour.nc_fixed_by = actor
    pour.save()
    lab.close_tasks_for(pour, "nc")
    _task(
        CODE_TASK,
        f"إعادة مطابقة عينات الصبّة بعد المعالجة — {_title(pour)} ({pour.ref})",
        pour,
        "code",
        actor=actor,
        audience=CODE,
    )
    audit.record(
        "concrete.nc.fixed",
        actor=actor,
        request=request,
        target=pour,
        meta={"decision": decision},
    )
    return pour


@transaction.atomic
def store(
    actor: User,
    pour: Pour,
    photos: Sequence[StoredFile],
    *,
    client_uuid: uuid.UUID | None = None,
    request: HttpLike = None,
) -> Pour:
    """«تأكيد التخزين بالحوض» with a photo."""

    def run(locked: Pour) -> None:
        _photos(actor, locked, PhotoStage.TANK, photos)
        locked.tank_at = timezone.now()
        locked.tank_by = actor
        locked.state = State.TANK
        locked.save()
        locked.specimens.update(in_tank=True, tank_date=_today())
        lab.close_tasks_for(locked, "tank")
        audit.record(
            "concrete.pour.stored", actor=actor, request=request, target=locked
        )

    return _once(pour, "tank", actor, client_uuid, (State.CODED,), run)


# Age groups ---------------------------------------------------------------------------


def _report(pour: Pour, age: int) -> AgeReport:
    report = AgeReport.objects.select_for_update().filter(pour=pour, age=age).first()
    if report is None:
        raise field_error("age", "age_unknown", "This pour has no such age.")
    return report


@transaction.atomic
def open_early(
    actor: User, pour: Pour, age: int, reason: str, *, request: HttpLike = None
) -> AgeReport:
    """«فتح مبكر»: an engineer lets an age be extracted before its date."""
    pour = _lock(pour, State.TANK)
    report = _report(pour, age)
    reason = reason.strip()[:500]
    if not reason:
        raise field_error("reason", "pour_reason_required", "Write the reason.")
    report.early_reason = reason
    report.early_at = timezone.now()
    report.early_by = actor
    report.save()
    audit.record(
        "concrete.age.opened_early",
        actor=actor,
        request=request,
        target=pour,
        meta={"age": age, "reason": reason},
    )
    return report


def is_due(report: AgeReport, today: datetime.date | None = None) -> bool:
    return rules.is_due(
        report.crush_date, today or _today(), opened_early=bool(report.early_at)
    )


@transaction.atomic
def extract(
    actor: User,
    pour: Pour,
    age: int,
    photos: Sequence[StoredFile],
    *,
    client_uuid: uuid.UUID | None = None,
    request: HttpLike = None,
) -> Pour:
    """«إخراج من الحوض» with a photo, on the crush date or once opened early."""

    def run(locked: Pour) -> None:
        report = _report(locked, age)
        if report.extracted_at is not None:
            return
        if not is_due(report):
            raise AgeNotDue()
        _photos(actor, locked, PhotoStage.EXTRACT, photos, age=age)
        now = timezone.now()
        report.extracted_at = now
        report.save()
        locked.specimens.filter(age=age).update(
            extracted=True, extracted_at=now, extracted_by=actor, in_tank=False
        )
        lab.close_tasks_for(locked, f"extract-{age}")
        audit.record(
            "concrete.age.extracted",
            actor=actor,
            request=request,
            target=locked,
            meta={"age": age},
        )

    return _once(pour, f"extract-{age}", actor, client_uuid, (State.TANK,), run)


def _decimal(value: Any) -> Decimal | None:
    if value in (None, ""):
        return None
    try:
        number = Decimal(to_latin_digits(str(value)).strip())
    except InvalidOperation:
        return None
    return number if number > 0 else None


@transaction.atomic
def save_results(
    actor: User,
    pour: Pour,
    age: int,
    rows: Sequence[Mapping[str, Any]],
    *,
    client_uuid: uuid.UUID | None = None,
    request: HttpLike = None,
) -> list[str]:
    """Saves the complete specimens; returns «S2 (قياس)» / «S2 (صورة)» for the rest.

    A row with no input is skipped. Each row: sid, weight, diameter, length,
    load, fracture, and photos {machine, weight, size} (new StoredFile ids;
    a specimen's earlier photos are kept when none is sent).
    """
    missing: list[str] = []

    def run(locked: Pour) -> None:
        report = _report(locked, age)
        if report.status != ReportStatus.DRAFT:
            raise ResultsLocked()
        if report.extracted_at is None:
            raise AgeNotExtracted()
        by_sid = {s.sid: s for s in locked.specimens.filter(age=age)}
        saved: list[str] = []
        for row in rows:
            specimen = by_sid.get(str(row.get("sid") or ""))
            if specimen is None:
                continue
            raw = [
                _decimal(row.get(name))
                for name in ("weight", "diameter", "length", "load")
            ]
            fracture = row.get("fracture")
            sent: Mapping[str, StoredFile | None] = row.get("photos") or {}
            if all(v is None for v in raw) and not fracture and not any(sent.values()):
                continue
            numbers = [v for v in raw if v is not None]
            if len(numbers) < len(raw) or fracture not in rules.FRACTURE_TYPES:
                missing.append(f"{specimen.sid} (قياس)")
                continue
            have = set(specimen.photos.values_list("stage", flat=True))
            if any(not sent.get(stage) and stage not in have for stage in CRUSH_PHOTOS):
                missing.append(f"{specimen.sid} (صورة)")
                continue
            for stage in CRUSH_PHOTOS:
                stored = sent.get(stage)
                if stored is not None:
                    specimen.photos.filter(stage=stage).delete()
                    _photos(actor, locked, stage, [stored], age=age, specimen=specimen)
            weight, diameter, length, load = numbers
            result = rules.crush(
                weight_g=weight, diameter_mm=diameter, length_mm=length, load_kn=load
            )
            specimen.weight, specimen.diameter = weight, diameter
            specimen.length, specimen.load = length, load
            specimen.fracture = int(fracture)
            specimen.area, specimen.mpa, specimen.kgf = (
                result.area,
                result.mpa,
                result.kgf,
            )
            specimen.density = result.density
            specimen.crushed = True
            specimen.extracted = True
            specimen.crushed_at = timezone.now()
            specimen.crushed_by = actor
            specimen.save()
            saved.append(specimen.sid)
        if saved:
            audit.record(
                "concrete.results.saved",
                actor=actor,
                request=request,
                target=locked,
                meta={"age": age, "saved": saved, "missing": missing},
            )

    _once(pour, f"results-{age}", actor, client_uuid, (State.TANK,), run)
    return missing


# The age report -----------------------------------------------------------------------


@transaction.atomic
def send(actor: User, pour: Pour, age: int, *, request: HttpLike = None) -> AgeReport:
    """«إرسال للمراجعة»: every specimen of the age has its results."""
    pour = _lock(pour, State.TANK)
    report = _report(pour, age)
    if report.status != ReportStatus.DRAFT:
        raise ReportWrongStatus()
    if pour.specimens.filter(age=age, crushed=False).exists():
        raise AgeNotCrushed()
    report.status = ReportStatus.REVIEW
    report.note = ""
    report.sent_at = timezone.now()
    report.sent_by = actor
    report.save()
    lab.close_tasks_for(pour, f"crush-{age}")
    _task(
        REVIEW_TASK,
        f"مراجعة تقرير خرسانة {age} يوم — {_title(pour)}",
        pour,
        f"review-{age}",
        actor=actor,
        audience=MANAGE,
    )
    audit.record(
        "concrete.report.sent",
        actor=actor,
        request=request,
        target=pour,
        meta={"age": age},
    )
    return report


@transaction.atomic
def approve_review(
    actor: User, pour: Pour, age: int, *, request: HttpLike = None
) -> AgeReport:
    pour = _lock(pour, State.TANK)
    report = _report(pour, age)
    if report.status != ReportStatus.REVIEW:
        raise ReportWrongStatus()
    report.status = ReportStatus.FINAL
    report.checked_at = timezone.now()
    report.checked_by = actor
    report.save()
    lab.close_tasks_for(pour, f"review-{age}")
    _task(
        FINAL_TASK,
        f"اعتماد نهائي — تقرير خرسانة {age} يوم — {_title(pour)}",
        pour,
        f"final-{age}",
        actor=actor,
        audience=FINAL,
    )
    audit.record(
        "concrete.report.reviewed",
        actor=actor,
        request=request,
        target=pour,
        meta={"age": age},
    )
    return report


def may_return(user: User, report: AgeReport) -> bool:
    codes = codes_for(user)
    if report.status == ReportStatus.REVIEW:
        return MANAGE in codes
    if report.status == ReportStatus.FINAL:
        return not codes.isdisjoint({MANAGE, FINAL})
    return False


@transaction.atomic
def send_back(
    actor: User, pour: Pour, age: int, reason: str, *, request: HttpLike = None
) -> AgeReport:
    """«إرجاع للتعديل»: back to draft, which unlocks the results (D-147 #3)."""
    pour = _lock(pour, State.TANK)
    report = _report(pour, age)
    if report.status not in (ReportStatus.REVIEW, ReportStatus.FINAL):
        raise ReportWrongStatus()
    if not may_return(actor, report):
        raise PermissionDenied()
    reason = reason.strip()[:500]
    if not reason:
        raise field_error("reason", "pour_reason_required", "Write the reason.")
    before = report.status
    report.status = ReportStatus.DRAFT
    report.note = reason
    report.checked_at = None
    report.checked_by = None
    report.save()
    lab.close_tasks_for(pour, f"review-{age}")
    lab.close_tasks_for(pour, f"final-{age}")
    _task(
        CRUSH_TASK,
        f"تعديل تقرير خرسانة {age} يوم (أُرجع) — {_title(pour)} — {reason}",
        pour,
        f"crush-{age}",
        actor=actor,
        audience=CRUSH,
    )
    audit.record(
        "concrete.report.returned",
        actor=actor,
        request=request,
        target=pour,
        before={"status": before},
        meta={"age": age, "reason": reason},
    )
    return report


@transaction.atomic
def final_approve(
    actor: User, pour: Pour, age: int, *, request: HttpLike = None
) -> AgeReport:
    """«الاعتماد النهائي»: the report number; the pour is issued when all are."""
    pour = _lock(pour, State.TANK)
    report = _report(pour, age)
    if report.status != ReportStatus.FINAL:
        raise ReportWrongStatus()
    report.status = ReportStatus.DONE
    report.note = ""
    report.approved_at = timezone.now()
    report.approved_by = actor
    report.number = rules.report_number(pour.code, age)
    report.save()
    lab.close_tasks_for(pour, f"final-{age}")
    if not pour.reports.exclude(status=ReportStatus.DONE).exists():
        pour.state = State.ISSUED
        pour.issued_at = timezone.now()
        pour.save()
        lab.close_tasks_for(pour)
    audit.record(
        "concrete.report.approved",
        actor=actor,
        request=request,
        target=pour,
        meta={"age": age, "number": report.number},
    )
    return report


# Reading ------------------------------------------------------------------------------


def tank_board(today: datetime.date | None = None) -> dict[str, list[AgeReport]]:
    """The age groups still in work: due (today, overdue, opened early) and coming."""
    day = today or _today()
    rows = (
        AgeReport.objects.filter(pour__state=State.TANK)
        .exclude(status=ReportStatus.DONE)
        .select_related("pour", "pour__customer")
        .order_by("crush_date", "pour_id", "age")
    )
    board: dict[str, list[AgeReport]] = {"due": [], "upcoming": []}
    for report in rows:
        board["due" if is_due(report, day) else "upcoming"].append(report)
    return board


def report_data(pour: Pour, age: int) -> dict[str, Any]:
    """The C39 report of one age, with the real receipt and crush dates (D-147)."""
    report = AgeReport.objects.filter(pour=pour, age=age).first()
    if report is None:
        raise field_error("age", "age_unknown", "This pour has no such age.")
    specimens = list(
        pour.specimens.filter(age=age).select_related("crushed_by").order_by("index")
    )
    first_load = pour.loads.order_by("order", "pk").first()
    crushed = [s for s in specimens if s.crushed]
    crushers = [s.crushed_by for s in crushed if s.crushed_by is not None]
    tested = max((s.crushed_at for s in crushed if s.crushed_at), default=None)
    settings_values = labsettings.all_values()
    return {
        "report": report,
        "pour": pour,
        "specimens": specimens,
        "spec_strength": rules.spec_strength(pour.strength),
        "avg_mpa": rules.average(s.mpa for s in crushed),
        "avg_kgf": rules.average(s.kgf for s in crushed),
        "slump": first_load.slump if first_load else "",
        "concrete_temp": first_load.concrete_temp if first_load else "",
        "cast_date": pour.cast_date,
        "received_date": (
            timezone.localdate(pour.received_at) if pour.received_at else None
        ),
        "tested_date": timezone.localdate(tested) if tested else None,
        "performed_by": who(crushers[0]) if crushers else "",
        "checked_by": who(report.checked_by) if report.checked_by else "",
        "approver_name": str(settings_values.get("letters.manager_name") or ""),
        "approver_title": str(settings_values.get("letters.manager_title") or ""),
    }


def pours() -> QuerySet[Pour]:
    return Pour.objects.select_related("customer", "project", "pour_tech", "receiver")
