"""The driller's field work, API side (P6-T05).

Route for the day (the rig's lane of the approved board), «وصلت الموقع» and
«توجد مشكلة», the 4 mandatory site photos, boreholes with layers, SPT and RQD,
and the submission gate (spec 30 §5.8). Every submission accepts an
`Idempotency-Key`, so the offline queue may resend it safely (D-125).
"""

import datetime
import math
import re
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, TypeVar

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ErrorDetail, ValidationError

from apps.accounts.models import User
from apps.core import audit, idempotency
from apps.core.models import FileKind, StoredFile
from apps.core.text import to_latin_digits
from apps.lab import services as lab

from . import dispatch, workflow
from .errors import DispatchNotApproved, LogNotOpen, NotOnHold, field_error
from .models import (
    Borehole,
    BoreholeLog,
    DispatchDay,
    FieldAction,
    Lane,
    Layer,
    LogLevel,
    LogStatus,
    PhotoSlot,
    ProjectLog,
    Rig,
    SitePhoto,
    SoilProject,
    SptReading,
    SptSkip,
    Stage,
    Stop,
    StopState,
)

ARRIVED_TASK = "soil.driller_arrived"
HOLD_TASK = "soil.site_followup"
CLAY_TASK = "soil.clay_sample"
WATER_TASK = "soil.water_remeasure"
HOLD_STAGE = "hold"
SITE_SLOTS = (PhotoSlot.NORTH, PhotoSlot.SOUTH, PhotoSlot.EAST, PhotoSlot.WEST)
MAX_BOREHOLE_PHOTOS = 3

# «توجد مشكلة» reasons (spec 30 §2.7).
PROBLEMS: dict[str, str] = {
    "owner_absent": "المالك لم يحضر / لا يوجد دخول",
    "occupied": "الأرض مشغولة أو فيها مبنى",
    "rig_fault": "عطل في الحفارة",
    "other": "أخرى",
}

T = TypeVar("T")


def _hold_key(project: SoilProject) -> str:
    return f"soil:hold:{project.pk}"


def _log_line(project: SoilProject, level: str, text: str) -> None:
    ProjectLog.objects.create(soil_project=project, level=level, text=text[:500])


def _once(
    kind: str,
    project: SoilProject,
    actor: User,
    client_uuid: uuid.UUID | None,
    action: Callable[[], T],
) -> tuple[T | None, bool]:
    """Runs `action` once per client UUID. A replay returns (None, False)."""
    result: list[T] = []

    def create() -> FieldAction:
        result.append(action())
        return FieldAction.objects.create(
            kind=kind, soil_project=project, actor=actor, client_uuid=client_uuid
        )

    _row, created = idempotency.create_once(FieldAction, client_uuid, create)
    return (result[0] if result else None), created


def _replayed(client_uuid: uuid.UUID | None) -> bool:
    """True when this submission was already handled (an offline resend)."""
    if client_uuid is None:
        return False
    return FieldAction.objects.filter(client_uuid=client_uuid).exists()


# Route ------------------------------------------------------------------------


def route(
    user: User, day: datetime.date, rig: Rig | None = None
) -> tuple[DispatchDay, Lane | None]:
    """The user's rig lane on an approved day: the given rig, else the rig the
    user drives, else the first rig."""
    board = DispatchDay.objects.filter(day=day).first()
    if board is None or board.approved_at is None:
        raise DispatchNotApproved()
    lanes = board.lanes.select_related("rig").order_by("rig__order", "rig_id")
    lane = None
    if rig is not None:
        lane = lanes.filter(rig=rig).first()
    if lane is None:
        lane = lanes.filter(rig__driller=user).first() or lanes.first()
    return board, lane


# Arrived / problem ----------------------------------------------------------------


def _visit_stop(stop: Stop) -> Stop:
    stop = Stop.objects.select_related(
        "lane__day", "lane__rig", "soil_project__customer"
    ).get(pk=stop.pk)
    if stop.lane is None or stop.lane.day.approved_at is None:
        raise DispatchNotApproved()
    if stop.soil_project is None:
        raise field_error("stop", "temporary_stop", "This appointment has no project.")
    return stop


def _new_log(project: SoilProject, stop: Stop, actor: User) -> BoreholeLog:
    log, created = BoreholeLog.objects.get_or_create(
        soil_project=project, defaults={"stop": stop, "arrived_by": actor}
    )
    if created:
        # Each borehole starts with one empty layer from 0 m (D-138 d), as the
        # driller's "add borehole" does on the device.
        for index in range(max(1, project.boreholes)):
            hole = Borehole.objects.create(
                log=log, name=f"B{index + 1}", position=index
            )
            Layer.objects.create(borehole=hole, position=0, depth_from=0)
    return log


@transaction.atomic
def arrived(
    actor: User, stop: Stop, client_uuid: uuid.UUID | None, *, request: Any = None
) -> BoreholeLog:
    """«وصلت الموقع»: the draft log with its boreholes, and word to the
    reviewer."""
    stop = _visit_stop(stop)
    project = stop.soil_project
    assert project is not None  # noqa: S101

    def act() -> BoreholeLog:
        log = _new_log(project, stop, actor)
        if log.status == LogStatus.HOLD:
            log.status = LogStatus.WORK
            log.hold_reason = ""
            log.hold_since = None
        if log.status == LogStatus.WORK:
            log.stop = stop
            log.arrived_at = timezone.now()
            log.arrived_by = actor
            log.save()
        stop.state = StopState.ARRIVED
        stop.save(update_fields=["state"])
        lab.open_task(
            ARRIVED_TASK,
            f"وصل الحفار لموقع {project.mg} — {project.customer.name}",
            audience="lab.soil.review",
            link=project,
            stage="arrived",
            due=timezone.localdate(),
            from_user=actor,
        )
        rig = stop.lane.rig.name if stop.lane else ""
        _log_line(project, LogLevel.MSG, f"وصل الحفار ({rig})")
        audit.record(
            "soil.field.arrived",
            actor=actor,
            request=request,
            target=project,
            meta={"stop": stop.pk},
        )
        return log

    _once("arrived", project, actor, client_uuid, act)
    return BoreholeLog.objects.get(soil_project=project)


@transaction.atomic
def problem(
    actor: User,
    stop: Stop,
    reason: str,
    note: str,
    client_uuid: uuid.UUID | None,
    *,
    request: Any = None,
) -> BoreholeLog:
    """«توجد مشكلة»: the site is suspended with a reason; the reviewer follows
    it up and a red alert stays until it is solved."""
    stop = _visit_stop(stop)
    project = stop.soil_project
    assert project is not None  # noqa: S101
    if reason not in PROBLEMS:
        raise field_error("reason", "invalid_choice", "Choose a reason.")
    why = PROBLEMS[reason] + (f" — {note.strip()}" if note.strip() else "")

    def act() -> None:
        log = _new_log(project, stop, actor)
        if log.status == LogStatus.REVIEW:
            raise LogNotOpen()
        log.status = LogStatus.HOLD
        log.hold_reason = why[:300]
        log.hold_since = timezone.now()
        log.save()
        stop.state = StopState.PROBLEM
        stop.problem = why[:300]
        stop.save(update_fields=["state", "problem"])
        client = project.customer.name
        lab.open_task(
            HOLD_TASK,
            f"متابعة موقع معلّق — {project.mg} ({client}) — {why}"[:500],
            audience="lab.soil.review",
            link=project,
            stage=HOLD_STAGE,
            due=timezone.localdate(),
            from_user=actor,
        )
        lab.raise_alert(
            "soil",
            "bad",
            f"موقع معلق — {project.mg} — {why}"[:500],
            key=_hold_key(project),
            record=project,
        )
        _log_line(project, LogLevel.WARN, f"علّق الحفار الموقع: {why}")
        audit.record(
            "soil.field.problem",
            actor=actor,
            request=request,
            target=project,
            meta={"stop": stop.pk, "reason": reason},
        )

    _once("problem", project, actor, client_uuid, act)
    return BoreholeLog.objects.get(soil_project=project)


@transaction.atomic
def resolve_hold(
    actor: User, project: SoilProject, *, note: str = "", request: Any = None
) -> SoilProject:
    """«حلت المشكلة — إرجاعه إلى التوزيع»: the stop goes to the waiting list
    and the project back to scheduling."""
    log = BoreholeLog.objects.select_for_update().filter(soil_project=project).first()
    if log is None or log.status != LogStatus.HOLD:
        raise NotOnHold()
    text = note.strip() or log.hold_reason
    log.status = LogStatus.WORK
    log.hold_reason = ""
    log.hold_since = None
    log.save(update_fields=["status", "hold_reason", "hold_since"])
    stop = project.stops.exclude(state=StopState.DONE).first()
    if stop is not None:
        stop.state = StopState.PLANNED
        stop.wait_reason = f"حُلّت المشكلة: {text}"[:300]
        stop.lane = None
        stop.save()
    project.refresh_from_db()
    if project.stage == Stage.SITE_WORK:
        workflow.move(
            actor, project, Stage.SCHEDULING, note=f"حلت المشكلة: {text}", system=True
        )
    lab.close_tasks_for(project, HOLD_STAGE)
    lab.close_tasks_for(project, dispatch.ROUTE_STAGE)
    lab.resolve_alerts(_hold_key(project))
    _log_line(project, LogLevel.OK, f"حُلّت المشكلة وأعيد إلى التوزيع — {text}")
    audit.record("soil.hold.resolved", actor=actor, request=request, target=project)
    return project


# The log ----------------------------------------------------------------------


def _open_log(log: BoreholeLog) -> BoreholeLog:
    log = BoreholeLog.objects.select_for_update().get(pk=log.pk)
    if log.status != LogStatus.WORK:
        raise LogNotOpen()
    return log


@transaction.atomic
def update_log(
    actor: User, log: BoreholeLog, data: Mapping[str, Any], *, request: Any = None
) -> BoreholeLog:
    log = _open_log(log)
    for name in ("ground_level", "street_levels", "notes"):
        if name in data:
            value = data[name]
            setattr(log, name, value.strip() if isinstance(value, str) else value)
    log.save()
    return log


@transaction.atomic
def add_photo(
    actor: User,
    log: BoreholeLog,
    slot: str,
    file: StoredFile,
    *,
    borehole: str = "",
    client_uuid: uuid.UUID | None = None,
    request: Any = None,
) -> SitePhoto:
    """A site photo (N/S/E/W replaces the earlier one) or a borehole photo."""
    if client_uuid is not None:
        sent = SitePhoto.objects.filter(client_uuid=client_uuid).first()
        if sent is not None:
            return sent
    log = _open_log(log)
    if file.kind != FileKind.IMAGE or file.created_by_id != actor.pk:
        raise field_error("file", "file_not_usable", "Upload a photo first.")
    if slot == PhotoSlot.BOREHOLE:
        if not log.boreholes.filter(name=borehole).exists():
            raise field_error("borehole", "invalid_choice", "Choose a borehole.")
        count = log.photos.filter(slot=slot, borehole_name=borehole).count()
        if count >= MAX_BOREHOLE_PHOTOS:
            raise field_error(
                "borehole", "too_many_photos", "A borehole has at most 3 photos."
            )
    else:
        borehole = ""

    def create() -> SitePhoto:
        if slot != PhotoSlot.BOREHOLE:
            log.photos.filter(slot=slot).delete()
        photo = SitePhoto.objects.create(
            log=log,
            slot=slot,
            borehole_name=borehole,
            file=file,
            client_uuid=client_uuid,
            created_by=actor,
        )
        audit.record(
            "soil.field.photo",
            actor=actor,
            request=request,
            target=log.soil_project,
            meta={"slot": slot, "borehole": borehole, "file": str(file.pk)},
        )
        return photo

    photo, _created = idempotency.create_once(SitePhoto, client_uuid, create)
    return photo


def _decimal(value: Any) -> Decimal | None:
    return None if value is None else Decimal(str(value))


def _is_clay(soil_type: str) -> bool:
    return bool(re.search(r"طين|\bclay\b", soil_type, re.IGNORECASE))


@transaction.atomic
def save_boreholes(
    actor: User,
    log: BoreholeLog,
    boreholes: Sequence[Mapping[str, Any]],
    client_uuid: uuid.UUID | None,
    *,
    request: Any = None,
) -> BoreholeLog:
    """Replaces the log's boreholes with these (whole-record save)."""
    if _replayed(client_uuid):
        return BoreholeLog.objects.get(pk=log.pk)
    log = _open_log(log)
    project = log.soil_project
    names = [str(b["name"]).strip() for b in boreholes]
    if len(set(names)) != len(names) or not all(names):
        raise field_error("boreholes", "unique", "Each borehole needs its own name.")

    def act() -> None:
        log.boreholes.all().delete()
        tomorrow = timezone.localdate() + datetime.timedelta(days=1)
        for index, data in enumerate(boreholes):
            hole = Borehole.objects.create(
                log=log,
                name=names[index],
                position=index,
                lat=_decimal(data.get("lat")),
                lng=_decimal(data.get("lng")),
                gps_accuracy=_decimal(data.get("gps_accuracy")),
                gps_source=data.get("gps_source", ""),
                outside_reason=data.get("outside_reason", ""),
                water_depth=data.get("water_depth", ""),
                water_reference=data.get("water_reference", ""),
                water_remeasure=bool(data.get("water_remeasure", False)),
                ground_level=data.get("ground_level", ""),
            )
            for order, layer in enumerate(data.get("layers", [])):
                Layer.objects.create(borehole=hole, position=order, **layer)
            for reading in data.get("spt", []):
                SptReading.objects.create(borehole=hole, **reading)
            if hole.water_remeasure:
                lab.open_task(
                    WATER_TASK,
                    f"إعادة قياس منسوب المياه الجوفية — {project.mg} "
                    f"({project.customer.name} — {hole.name})",
                    audience="lab.soil.drill",
                    link=project,
                    stage=f"water:{hole.name}",
                    due=tomorrow,
                    from_user=None,
                )
        clay = Layer.objects.filter(borehole__log=log)
        if not log.clay_sample_requested and any(
            _is_clay(layer.soil_type) for layer in clay
        ):
            log.clay_sample_requested = True
            log.save(update_fields=["clay_sample_requested"])
            lab.open_task(
                CLAY_TASK,
                f"جيب عينة طين فورًا — {project.mg} ({project.customer.name})",
                audience="lab.samples.manage",
                link=project,
                stage="clay",
                due=timezone.localdate(),
                from_user=None,
            )
        audit.record(
            "soil.field.saved",
            actor=actor,
            request=request,
            target=project,
            meta={"boreholes": len(boreholes)},
        )

    _once("boreholes", project, actor, client_uuid, act)
    return log


# The submission gate (spec 30 §5.8, 20 §5B) --------------------------------------

STEP = 1.5
EPS = 1e-9
_NUMBER = re.compile(r"\d+(?:\.\d+)?")


def kind_of(soil_type: str) -> str:
    text = soil_type.strip()
    if not text:
        return "none"
    if re.search(r"\(Other\)\s*$|^أخرى", text):
        return "other"
    if re.search(r"ردم|\bfill\b", text, re.IGNORECASE):
        return "fill"
    rock = (
        r"بازلت|جرانيت|صخر|basalt|granite|rock|andesite|rhyolite|limestone|"
        r"sandstone|diorite|scoria|tuff"
    )
    if re.search(rock, text, re.IGNORECASE):
        return "rock"
    return "soil"


def _fmt(depth: float) -> str:
    return f"{depth:g}"


def spt_slots(layers: Sequence[Layer], readings: Sequence[SptReading]) -> list[float]:
    """Depths owed an SPT reading: every 1.5 m inside soil layers, skipping the
    last half metre of a layer."""
    ends = [float(x.depth_to) for x in layers if x.depth_to is not None]
    ends += [float(r.depth_to) for r in readings if r.depth_to is not None]
    deepest = max(ends, default=0.0)
    depths: list[float] = []
    for layer in layers:
        if kind_of(layer.soil_type) != "soil":
            continue
        top = float(layer.depth_from)
        bottom = float(layer.depth_to) if layer.depth_to is not None else deepest
        k = max(1, math.ceil(top / STEP - EPS))
        while k * STEP < bottom - EPS:
            depth = round(k * STEP, 2)
            if bottom - depth > 0.5 and depth not in depths:
                depths.append(depth)
            k += 1
    return depths


def _reading_done(reading: SptReading) -> bool:
    if reading.skip == SptSkip.REFUSAL:
        return bool(reading.skip_blows) and bool(reading.skip_cm)
    if reading.skip == SptSkip.OTHER:
        return bool(reading.skip_text.strip())
    if reading.skip:
        return True
    return reading.n_value is not None


def spt_missing(layers: Sequence[Layer], readings: Sequence[SptReading]) -> list[float]:
    done = [float(r.depth_from) for r in readings if _reading_done(r)]
    return [
        d
        for d in spt_slots(layers, readings)
        if not any(abs(d - x) <= 0.5 + EPS for x in done)
    ]


def rqd_needed(layer: Layer) -> int:
    if layer.depth_to is not None and layer.depth_to > layer.depth_from:
        span = float(layer.depth_to - layer.depth_from)
        return max(1, math.ceil(span / STEP - EPS))
    return 1


def rqd_count(text: str) -> int:
    return len(_NUMBER.findall(to_latin_digits(text)))


@dataclass(frozen=True)
class Missing:
    code: str
    text: str
    borehole: str = ""


def missing(log: BoreholeLog) -> list[Missing]:
    """Everything still missing before the log can be sent (verbatim texts)."""
    items: list[Missing] = []
    photos = list(log.photos.all())
    slots = {p.slot for p in photos}
    if not all(slot in slots for slot in SITE_SLOTS):
        items.append(Missing("site_photos", "صور القطعة من الأربع جهات"))
    if not log.ground_level.strip():
        items.append(Missing("ground_level", "منسوب الأرض"))
    for hole in log.boreholes.prefetch_related("layers", "spt"):
        items.extend(_borehole_missing(hole, photos))
    return items


def _borehole_missing(hole: Borehole, photos: Sequence[SitePhoto]) -> list[Missing]:
    name = hole.name
    layers = list(hole.layers.all())
    readings = list(hole.spt.all())
    if not any(layer.depth_to is not None for layer in layers):
        return [Missing("borehole_undescribed", f"توصيف {name}", name)]
    items: list[Missing] = []
    kinds = [kind_of(layer.soil_type) for layer in layers]
    if "none" in kinds:
        items.append(Missing("layer_type", f"نوع طبقة في {name}", name))
    if any(
        k == "other" and not x.note.strip() for k, x in zip(kinds, layers, strict=True)
    ):
        items.append(Missing("layer_other_note", f'وصف الطبقة "أخرى" في {name}', name))
    if any(
        k not in ("fill", "none") and not x.colour
        for k, x in zip(kinds, layers, strict=True)
    ):
        items.append(Missing("layer_colour", f"لون طبقات {name}", name))
    if any(
        x.boulders and (x.boulders_percent is None or not 0 < x.boulders_percent <= 100)
        for x in layers
    ):
        items.append(
            Missing("boulders_percent", f"نسبة الحجارة أو البولدرز في {name}", name)
        )
    gaps = spt_missing(layers, readings)
    if gaps:
        depths = " و ".join(_fmt(d) for d in gaps)
        items.append(
            Missing("spt_missing", f"ضربات SPT في {name} على عمق {depths} م", name)
        )
    short = []
    for kind, layer in zip(kinds, layers, strict=True):
        if kind == "rock" and rqd_count(layer.rqd) < rqd_needed(layer):
            end = _fmt(float(layer.depth_to)) if layer.depth_to is not None else "نهاية"
            top = _fmt(float(layer.depth_from))
            short.append(f"طبقة {top}\u2013{end} تحتاج {rqd_needed(layer)}")
    if short:
        items.append(
            Missing(
                "rqd_missing", f"RQD في {name} (كل 1.5 م: {'، '.join(short)})", name
            )
        )
    if hole.lat is None or hole.lng is None:
        items.append(Missing("borehole_location", f"لوكيشن {name}", name))
    own = [
        p for p in photos if p.slot == PhotoSlot.BOREHOLE and p.borehole_name == name
    ]
    if len(own) < 2:
        items.append(Missing("borehole_photos", f"صور {name} (صورتين على الأقل)", name))
    return items


@transaction.atomic
def submit(
    actor: User,
    log: BoreholeLog,
    client_uuid: uuid.UUID | None,
    *,
    request: Any = None,
) -> BoreholeLog:
    """«إرسال للمهندس»: refused while anything is missing; then the project
    moves to description (stage 5)."""
    project = log.soil_project
    if _replayed(client_uuid):
        return BoreholeLog.objects.get(pk=log.pk)
    log = _open_log(log)
    gaps = missing(log)
    if gaps:
        errors: dict[str, list[ErrorDetail]] = {}
        for item in gaps:
            errors.setdefault(item.borehole or "site", []).append(
                ErrorDetail(item.text, code=item.code)
            )
        raise ValidationError(errors)

    def act() -> None:
        log.status = LogStatus.REVIEW
        log.submitted_at = timezone.now()
        log.save(update_fields=["status", "submitted_at"])
        if log.stop is not None:
            log.stop.state = StopState.DONE
            log.stop.save(update_fields=["state"])
        project.refresh_from_db()
        if project.stage == Stage.SITE_WORK:
            workflow.move(actor, project, Stage.DESCRIPTION, system=True)
        lab.close_tasks_for(project, dispatch.ROUTE_STAGE)
        lab.close_tasks_for(project, "arrived")
        count = log.photos.count()
        _log_line(
            project,
            LogLevel.OK,
            f"وصل لوج الحفار ومعه {count} صورة (الجهات الأربع وصور الجسات)، "
            "وبانتظار التوصيف والاعتماد",
        )
        audit.record(
            "soil.field.submitted", actor=actor, request=request, target=project
        )

    _once("submit", project, actor, client_uuid, act)
    return log
