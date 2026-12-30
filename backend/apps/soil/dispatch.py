"""The dispatch board «توزيع جسات غدًا» (P6-T04, D-130).

One `DispatchDay` per execution day, one `Lane` per active `Rig`, ordered
`Stop`s on each lane. A stop without a lane is on the waiting list
(«بانتظار موعد»). Every change is written to the change log; once the day is
approved, a change also tells the lane's driller («تعديل على مسار غدًا»).
Approval is refused while any stop's plot is unapproved (spec 30 §5.12).
"""

import datetime
import secrets
import string
from collections.abc import Iterable, Mapping
from typing import Any

from django.db import transaction
from django.db.models import Max, Q, QuerySet
from django.utils import timezone

from apps.accounts.models import User
from apps.core import audit
from apps.core.text import search_key
from apps.lab import services as lab

from . import workflow
from .errors import (
    AlreadyScheduled,
    DispatchEmpty,
    NotSchedulable,
    PaymentRequired,
    PlotsUnapproved,
    RigOff,
    StopNotOnBoard,
    StopNotWaiting,
    StopVisited,
    field_error,
)
from .models import (
    DispatchChange,
    DispatchDay,
    Lane,
    LogLevel,
    ProjectLog,
    Rig,
    SoilProject,
    Stage,
    Stop,
    StopState,
)

ROUTE_TASK = "soil.route"
ROUTE_CHANGE_TASK = "soil.route_change"
ENGINEER_TASK = "soil.engineer_visit"
ROUTE_STAGE = "route"
DRILL_CODE = "lab.soil.drill"
# Who may go with a rig as its stop's engineer (D-140 #1).
ENGINEER_CODES = ("lab.soil.describe", "lab.soil.review")
TEMP_TAG = "مؤقت"
NEW_TAG = "جديد"


def tomorrow() -> datetime.date:
    return timezone.localdate() + datetime.timedelta(days=1)


def _who(user: User | None) -> str:
    if user is None:
        return "النظام"
    return user.display_name or user.username


def _project_log(project: SoilProject | None, level: str, text: str) -> None:
    if project is not None:
        ProjectLog.objects.create(soil_project=project, level=level, text=text[:500])


# Rigs -------------------------------------------------------------------------


def drillers() -> QuerySet[User]:
    """Active people who hold `lab.soil.drill`, for a rig's driller (D-138 b)."""
    users = User.objects.filter(is_active=True)
    holders = users.filter(
        Q(is_superuser=True)
        | Q(roles__permissions__code=DRILL_CODE, roles__permissions__is_active=True)
    )
    return holders.distinct().order_by("display_name", "username")


def engineers() -> QuerySet[User]:
    """Active people who hold `lab.soil.describe` or `lab.soil.review`, for a
    stop's accompanying engineer (D-140 #1)."""
    users = User.objects.filter(is_active=True)
    holders = users.filter(
        Q(is_superuser=True)
        | Q(
            roles__permissions__code__in=ENGINEER_CODES,
            roles__permissions__is_active=True,
        )
    )
    return holders.distinct().order_by("display_name", "username")


@transaction.atomic
def save_rig(
    actor: User,
    data: Mapping[str, Any],
    rig: Rig | None = None,
    *,
    request: Any = None,
) -> Rig:
    created = rig is None
    target = rig or Rig()
    before = {} if created else _rig_snapshot(target)
    for name in ("name", "order", "is_active", "driller"):
        if name in data:
            setattr(target, name, data[name])
    target.name = target.name.strip()
    if Rig.objects.filter(name=target.name).exclude(pk=target.pk).exists():
        raise field_error("name", "unique", "Another rig has this name.")
    target.save()
    audit.record(
        "soil.rig.created" if created else "soil.rig.updated",
        actor=actor,
        request=request,
        target=target,
        before=before or None,
        after=_rig_snapshot(target),
    )
    return target


def _rig_snapshot(rig: Rig) -> dict[str, Any]:
    return {
        "name": rig.name,
        "order": rig.order,
        "is_active": rig.is_active,
        "driller": rig.driller_id,
    }


# Days and lanes ---------------------------------------------------------------


def get_day(day: datetime.date) -> DispatchDay:
    """The day's board, with a lane for every active rig."""
    board, _created = DispatchDay.objects.get_or_create(day=day)
    have = set(board.lanes.values_list("rig_id", flat=True))
    for rig in Rig.objects.filter(is_active=True).exclude(pk__in=have):
        Lane.objects.get_or_create(day=board, rig=rig)
    return board


def _locked_day(day: DispatchDay) -> DispatchDay:
    return DispatchDay.objects.select_for_update().get(pk=day.pk)


def _recipients(lane: Lane) -> dict[str, Any]:
    if lane.rig.driller_id is not None and lane.rig.driller is not None:
        return {"assignee": lane.rig.driller}
    return {"audience": DRILL_CODE}


def _change(
    actor: User | None,
    day: DispatchDay | None,
    text: str,
    *,
    project: SoilProject | None = None,
    lanes: Iterable[tuple[Lane, str]] = (),
) -> None:
    """Writes the change log and the project's log; after approval also tells
    each lane's driller."""
    DispatchChange.objects.create(day=day, text=text[:500], actor=actor)
    _project_log(project, LogLevel.INFO, f"{text} — {_who(actor)}")
    if day is None or day.approved_at is None:
        return
    for lane, suffix in lanes:
        lab.open_task(
            ROUTE_CHANGE_TASK,
            f"تعديل على مسار غدًا: {text}{suffix}"[:500],
            link=project,
            stage=f"change:{DispatchChange.objects.count()}",
            due=day.day,
            from_user=actor,
            **_recipients(lane),
        )


def _reopen(actor: User | None, day: DispatchDay, project: SoilProject | None) -> None:
    if day.approved_at is None:
        return
    day.approved_at = None
    day.approved_by = None
    day.save(update_fields=["approved_at", "approved_by"])
    DispatchChange.objects.create(
        day=day, text="أعيد فتح التوزيع المعتمد ويحتاج اعتماد", actor=actor
    )
    _project_log(
        project, LogLevel.WARN, "أعيد فتح التوزيع المعتمد ويحتاج اعتماد الجدولة"
    )


def _renumber(lane: Lane | None, order: list[Stop]) -> None:
    for index, stop in enumerate(order):
        if stop.position != index or stop.lane_id != (lane.pk if lane else None):
            stop.position = index
            stop.lane = lane
            stop.save(update_fields=["position", "lane"])


def _lane_stops(lane: Lane) -> list[Stop]:
    return list(lane.stops.order_by("position", "pk"))


def _append(lane: Lane | None, stop: Stop) -> None:
    if lane is None:
        top = Stop.objects.filter(lane__isnull=True).aggregate(m=Max("position"))
    else:
        top = lane.stops.aggregate(m=Max("position"))
    stop.lane = lane
    stop.position = (top["m"] + 1) if top["m"] is not None else 0
    stop.save()


def _on_board(project: SoilProject) -> Stop | None:
    return project.stops.exclude(state=StopState.DONE).first()


def _require_lane_on(lane: Lane) -> None:
    if lane.is_off:
        raise RigOff()


def _require_schedulable(project: SoilProject) -> None:
    if project.stage != Stage.SCHEDULING:
        raise NotSchedulable()
    if not project.is_paid_for_dispatch:
        raise PaymentRequired()


def _stop_for(project: SoilProject) -> Stop:
    time = "8:00 ص" if project.client_attends else ""
    return Stop(
        soil_project=project,
        district=project.district,
        priority=project.priority,
        note=project.visit_notes,
        time=time,
        tag=NEW_TAG,
    )


@transaction.atomic
def place_new(actor: User | None, project: SoilProject) -> Stop | None:
    """A paid project's stop on tomorrow's board: the lane that already has a
    stop in the same district, else the lane with the fewest stops."""
    if _on_board(project) is not None:
        return None
    day = _locked_day(get_day(tomorrow()))
    lanes = list(
        day.lanes.filter(is_off=False, rig__is_active=True)
        .select_related("rig")
        .order_by("rig__order", "rig_id")
    )
    stop = _stop_for(project)
    if not lanes:
        stop.wait_reason = "لا توجد حفارة متاحة"
        _append(None, stop)
        _project_log(project, LogLevel.WARN, "لا توجد حفارة متاحة: أضيف إلى الانتظار")
        return stop
    key = search_key(project.district)
    lane = None
    why = "لأنها الأقل مواقع"
    if key:
        for candidate in lanes:
            districts = candidate.stops.values_list("district", flat=True)
            if any(search_key(d) == key for d in districts):
                lane = candidate
                why = f"لأن لديها موقعًا آخر في {project.district}"
                break
    if lane is None:
        counts = {item.pk: item.stops.count() for item in lanes}
        lane = min(lanes, key=lambda item: counts[item.pk])
    _append(lane, stop)
    _project_log(
        project, LogLevel.OK, f"أضيف إلى توزيع الغد على {lane.rig.name} ({why})"
    )
    _reopen(actor, day, project)
    return stop


@transaction.atomic
def set_lane_off(actor: User, lane: Lane, off: bool, *, request: Any = None) -> Lane:
    lane = Lane.objects.select_for_update().select_related("rig", "day").get(pk=lane.pk)
    if lane.is_off != off:
        lane.is_off = off
        lane.save(update_fields=["is_off"])
        text = f"عُطّلت {lane.rig.name}" if off else f"شُغّلت {lane.rig.name}"
        DispatchChange.objects.create(day=lane.day, text=text, actor=actor)
        audit.record(
            "soil.dispatch.changed",
            actor=actor,
            request=request,
            target=lane.day,
            meta={"change": "lane_off", "rig": lane.rig_id, "off": off},
        )
    return lane


def _temp_code() -> str:
    alphabet = string.ascii_uppercase + string.digits
    return "TMP-" + "".join(secrets.choice(alphabet) for _ in range(4))


@transaction.atomic
def add_stop(
    actor: User,
    lane: Lane,
    data: Mapping[str, Any],
    *,
    request: Any = None,
) -> Stop:
    """«+ إضافة موعد»: a project at scheduling, or a temporary appointment."""
    lane = Lane.objects.select_related("rig", "day").get(pk=lane.pk)
    _require_lane_on(lane)
    project: SoilProject | None = data.get("soil_project")
    if project is not None:
        _require_schedulable(project)
        waiting = project.stops.filter(lane__isnull=True).first()
        if waiting is None and _on_board(project) is not None:
            raise AlreadyScheduled()
        stop = waiting or _stop_for(project)
        stop.wait_reason = ""
        code, name = project.mg, project.customer.name
    else:
        name = (data.get("temp_name") or "").strip()
        if not name:
            raise field_error("temp_name", "required", "Write the temporary name.")
        stop = Stop(
            temp_code=_temp_code(),
            temp_name=name,
            district=(data.get("district") or "").strip(),
            tag=TEMP_TAG,
        )
        code = stop.temp_code
    if data.get("time"):
        stop.time = data["time"].strip()
    if data.get("note"):
        note = data["note"].strip()
        stop.note = f"{stop.note} + {note}" if stop.note else note
    _append(lane, stop)
    text = f"أضيف موعد {code} — {name} إلى {lane.rig.name}"
    _change(actor, lane.day, text, project=project, lanes=[(lane, "")])
    audit.record(
        "soil.dispatch.changed",
        actor=actor,
        request=request,
        target=lane.day,
        meta={"change": "added", "stop": stop.pk, "code": code},
    )
    return stop


def _board_stop(stop: Stop) -> Stop:
    stop = Stop.objects.select_for_update().get(pk=stop.pk)
    if stop.lane_id is None:
        raise StopNotOnBoard()
    if stop.state != StopState.PLANNED:
        raise StopVisited()
    return Stop.objects.select_related(
        "lane__rig", "lane__day", "soil_project__customer"
    ).get(pk=stop.pk)


@transaction.atomic
def move_stop(
    actor: User,
    stop: Stop,
    lane: Lane,
    position: int | None = None,
    *,
    request: Any = None,
) -> Stop:
    """«نقل»: to another lane (or day), or to another place in its lane."""
    stop = _board_stop(stop)
    assert stop.lane is not None  # noqa: S101
    source = stop.lane
    target = Lane.objects.select_related("rig", "day").get(pk=lane.pk)
    _require_lane_on(target)
    order = [s for s in _lane_stops(target) if s.pk != stop.pk]
    index = len(order) if position is None else max(0, min(position, len(order)))
    order.insert(index, stop)
    if source.pk != target.pk:
        _renumber(source, [s for s in _lane_stops(source) if s.pk != stop.pk])
    _renumber(target, order)
    if source.pk != target.pk:
        text = f"نقل {stop.code} من {source.rig.name} إلى {target.rig.name}"
        if source.day_id != target.day_id:
            text += f" يوم {target.day.day.isoformat()}"
        _change(
            actor,
            target.day,
            text,
            project=stop.soil_project,
            lanes=[(source, " — أزيل من مسارك"), (target, "")],
        )
        if source.day_id != target.day_id:
            _undispatch(actor, stop, source.day)
            _reopen(actor, target.day, stop.soil_project)
    audit.record(
        "soil.dispatch.changed",
        actor=actor,
        request=request,
        target=target.day,
        meta={"change": "moved", "stop": stop.pk, "lane": target.pk, "at": index},
    )
    return stop


def _undispatch(actor: User | None, stop: Stop, day: DispatchDay) -> None:
    """A stop that leaves an approved day takes its project back to scheduling."""
    project = stop.soil_project
    if project is None or day.approved_at is None:
        return
    project.refresh_from_db()
    if project.stage == Stage.SITE_WORK:
        workflow.move(
            actor,
            project,
            Stage.SCHEDULING,
            note="أزيل من التوزيع المعتمد",
            system=True,
        )
        lab.close_tasks_for(project, ROUTE_STAGE)


@transaction.atomic
def remove_stop(actor: User, stop: Stop, reason: str, *, request: Any = None) -> None:
    """«حذف» with a reason: a project's stop goes to the waiting list; a
    temporary appointment is deleted."""
    stop = _board_stop(stop)
    assert stop.lane is not None  # noqa: S101
    lane = stop.lane
    reason = reason.strip()
    if not reason:
        raise field_error("reason", "required", "Give the reason.")
    text = f"أزيل موعد {stop.code} من {lane.rig.name} — السبب: {reason}"
    project = stop.soil_project
    _change(actor, lane.day, text, project=project, lanes=[(lane, "")])
    audit.record(
        "soil.dispatch.changed",
        actor=actor,
        request=request,
        target=lane.day,
        meta={"change": "removed", "code": stop.code, "reason": reason},
    )
    if project is None:
        stop.delete()
    else:
        stop.wait_reason = reason
        _append(None, stop)
        _undispatch(actor, stop, lane.day)
    _renumber(lane, _lane_stops(lane))


@transaction.atomic
def swap_stop(
    actor: User,
    stop: Stop,
    project: SoilProject,
    reason: str,
    *,
    request: Any = None,
) -> Stop:
    """«استبدال»: another project takes this stop's place and time; this one
    waits with the reason."""
    stop = _board_stop(stop)
    assert stop.lane is not None  # noqa: S101
    lane = stop.lane
    reason = reason.strip()
    if not reason:
        raise field_error("reason", "required", "Give the reason.")
    _require_schedulable(project)
    waiting = project.stops.filter(lane__isnull=True).first()
    if waiting is None and _on_board(project) is not None:
        raise AlreadyScheduled()
    new = waiting or _stop_for(project)
    new.wait_reason = ""
    new.time = stop.time
    new.lane = lane
    new.position = stop.position
    new.save()
    old_project = stop.soil_project
    text = f"استبدل {stop.code} بـ {project.mg} في {lane.rig.name} — السبب: {reason}"
    _change(actor, lane.day, text, project=project, lanes=[(lane, "")])
    _project_log(old_project, LogLevel.INFO, f"{text} — {_who(actor)}")
    if old_project is None:
        stop.delete()
    else:
        stop.wait_reason = reason
        _append(None, stop)
        _undispatch(actor, stop, lane.day)
    _reopen(actor, lane.day, project)
    audit.record(
        "soil.dispatch.changed",
        actor=actor,
        request=request,
        target=lane.day,
        meta={"change": "swapped", "old": stop.code, "new": project.mg},
    )
    return new


@transaction.atomic
def place_waiting(actor: User, stop: Stop, lane: Lane, *, request: Any = None) -> Stop:
    """«إضافة إلى…»: a waiting stop goes onto a lane."""
    stop = Stop.objects.select_for_update().get(pk=stop.pk)
    if stop.lane_id is not None:
        raise StopNotWaiting()
    lane = Lane.objects.select_related("rig", "day").get(pk=lane.pk)
    _require_lane_on(lane)
    if stop.soil_project is not None:
        _require_schedulable(stop.soil_project)
    stop.wait_reason = ""
    stop.state = StopState.PLANNED
    stop.problem = ""
    _append(lane, stop)
    text = f"أضيف {stop.code} من قائمة الانتظار إلى {lane.rig.name}"
    _change(actor, lane.day, text, project=stop.soil_project, lanes=[(lane, "")])
    _reopen(actor, lane.day, stop.soil_project)
    audit.record(
        "soil.dispatch.changed",
        actor=actor,
        request=request,
        target=lane.day,
        meta={"change": "placed", "stop": stop.pk, "lane": lane.pk},
    )
    return stop


STOP_FIELDS = (
    "time",
    "note",
    "priority",
    "engineer",
    "engineer_check",
    "merged_with_previous",
    "total_boreholes",
    "total_cores",
)


@transaction.atomic
def update_stop(
    actor: User, stop: Stop, data: Mapping[str, Any], *, request: Any = None
) -> Stop:
    """Engineer, time, note, merge and totals: saved, not logged (spec 30 §7.7)."""
    stop = Stop.objects.select_for_update().get(pk=stop.pk)
    changed = {}
    for name in STOP_FIELDS:
        if name in data:
            value = data[name]
            if isinstance(value, str):
                value = value.strip()
            setattr(stop, name, value)
            changed[name] = value.pk if isinstance(value, User) else value
    if changed:
        stop.save()
        audit.record(
            "soil.dispatch.changed",
            actor=actor,
            request=request,
            target=stop.lane.day if stop.lane else None,
            meta={"change": "stop_updated", "stop": stop.pk, "fields": sorted(changed)},
        )
    return stop


def unapproved_plots(day: DispatchDay) -> list[str]:
    """MG numbers of the day's stops whose plot is not approved."""
    stops = Stop.objects.filter(
        lane__day=day,
        soil_project__plot__isnull=False,
        soil_project__plot__approved_at__isnull=True,
    ).select_related("soil_project")
    return sorted({s.code for s in stops})


def _groups(stops: list[Stop]) -> list[list[Stop]]:
    groups: list[list[Stop]] = []
    for stop in stops:
        if stop.merged_with_previous and groups:
            groups[-1].append(stop)
        else:
            groups.append([stop])
    return groups


def _group_text(lane: Lane, index: int, group: list[Stop]) -> str:
    head = group[0]
    if len(group) == 1:
        return (
            f"{lane.rig.name}: {index}) {head.code} — {head.client} — "
            f"{head.district or '—'}"
        )
    codes = " + ".join(s.code for s in group)
    bh = head.total_boreholes if head.total_boreholes is not None else "؟"
    core = head.total_cores if head.total_cores is not None else "؟"
    return f"{lane.rig.name}: {index}) موقع مدموج — {codes} — سوّي {bh} جسة، خرم {core}"


@transaction.atomic
def approve(actor: User, day: DispatchDay, *, request: Any = None) -> DispatchDay:
    """«اعتماد التوزيع»: tasks to each rig and accompanying engineer; projects
    move to site work."""
    day = _locked_day(day)
    lanes = list(day.lanes.select_related("rig", "rig__driller"))
    stops = Stop.objects.filter(lane__day=day)
    if not stops.exists():
        raise DispatchEmpty()
    if stops.filter(lane__is_off=True).exists():
        raise RigOff()
    missing = unapproved_plots(day)
    if missing:
        raise PlotsUnapproved(
            f"Approve the plots of every stop before the dispatch: {', '.join(missing)}"
        )
    for lane in lanes:
        lane_stops = list(
            lane.stops.select_related("soil_project__customer", "engineer").order_by(
                "position", "pk"
            )
        )
        for index, group in enumerate(_groups(lane_stops), start=1):
            lab.open_task(
                ROUTE_TASK,
                _group_text(lane, index, group),
                link=group[0].soil_project,
                stage=ROUTE_STAGE,
                due=day.day,
                from_user=actor,
                **_recipients(lane),
            )
        for stop in lane_stops:
            project = stop.soil_project
            if stop.engineer is not None:
                lab.open_task(
                    ENGINEER_TASK,
                    f"موقع {stop.code} — {stop.client} ({stop.district or '—'}) — "
                    f"{stop.engineer_check or 'حضور الموقع'} — تتحرك مع الحفار",
                    assignee=stop.engineer,
                    link=project,
                    stage=f"engineer:{day.day.isoformat()}",
                    due=day.day,
                    from_user=actor,
                )
            if stop.tag:
                stop.tag = ""
                stop.save(update_fields=["tag"])
            if project is None:
                continue
            if project.stage == Stage.SCHEDULING:
                workflow.move(actor, project, Stage.SITE_WORK, system=True)
            _project_log(
                project,
                LogLevel.OK,
                f"اعتمد {_who(actor)} التوزيع، ونزلت المهمة لـ {lane.rig.name}",
            )
    day.approved_at = timezone.now()
    day.approved_by = actor
    day.save(update_fields=["approved_at", "approved_by"])
    DispatchChange.objects.create(day=day, text="اعتمد التوزيع", actor=actor)
    audit.record(
        "soil.dispatch.approved",
        actor=actor,
        request=request,
        target=day,
        meta={"day": day.day.isoformat(), "stops": stops.count()},
    )
    return day


def waiting_list() -> list[Stop]:
    return list(
        Stop.objects.filter(lane__isnull=True)
        .exclude(Q(state=StopState.DONE))
        .select_related("soil_project__customer", "soil_project__plot")
        .order_by("position", "pk")
    )
