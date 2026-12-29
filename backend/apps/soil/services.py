"""Soil requests and registration, deeds, locations and plots (P6-T02, P6-T03).

`register` is the old «اتفاق» form and the inbox's «اعتماد وفتح الملف»: it takes
the next MG number, links the master customer, plot and project, and runs the
automatic pipeline (spec §6.1): deed, location in UTM 37, the plot and its
approval task, the payment gate, and a stop on tomorrow's dispatch. Each step
writes a line in the project's log («ما أنجزه النظام تلقائيًا»).

Permissions are the views' job; what must hold for the data is checked here.
"""

from collections.abc import Mapping
from decimal import Decimal, InvalidOperation
from typing import Any

from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from django.http import HttpRequest
from django.utils import timezone
from rest_framework.request import Request

from apps.accounts.models import User
from apps.ai import service as ai
from apps.core import audit, counters, idempotency, trial
from apps.core.models import FileKind, StoredFile
from apps.core.text import plot_key, search_key
from apps.lab import services as lab
from apps.lab.models import InboxItem
from apps.master import services as master
from apps.master.models import DEFAULT_CITY, Customer, Plot
from apps.settlement.models import CalculationSet

from . import dispatch, geo, workflow
from .errors import DeedMissing, PlotMissing, field_error
from .models import LogLevel, PayStatus, ProjectLog, SoilProject, Stage

HttpLike = HttpRequest | Request | None

PLOT_TASK = "soil.plot_approval"
PLOT_FIX_TASK = "soil.plot_correction"
PLOT_STAGE = "plot"

# What `register` and `update_project` may set directly.
PROJECT_FIELDS = (
    "office",
    "party_type",
    "party_name",
    "agreed_by",
    "building_type",
    "floors",
    "city",
    "district",
    "plan",
    "plot_number",
    "boreholes",
    "borehole_plan",
    "priority",
    "is_big",
    "price",
    "pay_status",
    "pay_exception",
    "client_attends",
    "consultant_attends",
    "consultant_number",
    "bentonite",
    "engineer_attends",
    "notes",
    "opened_on",
)
DEED_KINDS = (FileKind.PDF, FileKind.IMAGE)


def log(project: SoilProject, level: str, text: str) -> None:
    ProjectLog.objects.create(soil_project=project, level=level, text=text[:500])


def who(user: User | None) -> str:
    if user is None:
        return "النظام"
    return user.display_name or user.username


def _alert_key(kind: str, value: object) -> str:
    return f"soil:{kind}:{value}"


def unpaid_key(project: SoilProject) -> str:
    return _alert_key("unpaid", project.pk)


def plot_key_for_alert(plot: Plot) -> str:
    return _alert_key("plot", plot.pk)


def _snapshot(project: SoilProject) -> dict[str, Any]:
    values: dict[str, Any] = {}
    for name in ("mg", "stage", *PROJECT_FIELDS):
        value = getattr(project, name if name != "office" else "office_id")
        if isinstance(value, Decimal):
            value = str(value)
        elif hasattr(value, "isoformat"):
            value = value.isoformat()
        values[name] = value
    values["customer"] = project.customer_id
    values["plot"] = project.plot_id
    return values


# Registration ------------------------------------------------------------------


def _next_mg(is_trial: bool) -> str:
    if is_trial:
        return trial.trial_number("TEST")
    return f"MG-{counters.allocate('MG')}"


def _customer(actor: User, data: Mapping[str, Any], request: HttpLike) -> Customer:
    customer: Customer | None = data.get("customer")
    if customer is not None:
        if customer.is_archived:
            raise field_error(
                "customer", "archived", "This record is archived. Restore it first."
            )
        return customer
    new = data.get("new_customer")
    if not new:
        raise field_error("customer", "required", "Choose or add the customer.")
    return master.create_customer(actor, new, request=request)


def _find_or_create_plot(
    actor: User, project: SoilProject, request: HttpLike
) -> Plot | None:
    key = plot_key(project.plan, project.plot_number)
    if key is None:
        return None
    city = project.city or DEFAULT_CITY
    found: Plot | None = Plot.objects.filter(city_key=search_key(city), key=key).first()
    if found is not None:
        return found
    values: dict[str, Any] = {
        "city": city,
        "plan": project.plan,
        "plot_number": project.plot_number,
        "district": project.district,
    }
    if project.lat is not None and project.lng is not None:
        values.update(lat=project.lat, lng=project.lng)
    created: Plot = master.create_plot(actor, values, request=request)
    return created


def _ask_plot_approval(project: SoilProject, plot: Plot, actor: User | None) -> None:
    where = f"{project.district or '—'} — قطعة {project.plot_number}"
    lab.open_task(
        PLOT_TASK,
        f"اعتماد حدود القطعة — {project.mg} ({where})",
        audience="master.plot.approve",
        link=project,
        stage=PLOT_STAGE,
        due=timezone.localdate(),
        from_user=actor,
    )
    lab.raise_alert(
        "soil",
        "warn",
        f"حدود قطعة جديدة بانتظار اعتمادك — {project.mg} — {where}",
        key=plot_key_for_alert(plot),
        record=project,
    )


def _location_line(project: SoilProject) -> str:
    assert project.lat is not None and project.lng is not None  # noqa: S101
    easting, northing = geo.to_utm(float(project.lat), float(project.lng))
    text = (
        f"لوكيشن الموقع: {project.lat}, {project.lng} — "
        f"UTM 37: {easting:.0f} E, {northing:.0f} N"
    )
    if project.location_approximate:
        text += " (تقريبي: مركز عرض الخريطة في الرابط)"
    return text


def _apply_location(project: SoilProject, data: Mapping[str, Any]) -> None:
    """Sets lat/lng from `location` text or numbers. Raises a field error."""
    point = resolve_point(data)
    if point is not None:
        project.lat = Decimal(f"{point.lat:.6f}")
        project.lng = Decimal(f"{point.lng:.6f}")
        project.location_approximate = point.approximate


def resolve_point(data: Mapping[str, Any]) -> geo.Point | None:
    """A point from `location` (text or a map link), `lat`/`lng` or
    `easting`/`northing`; None when none is given."""
    text = (data.get("location") or "").strip()
    if text:
        point = geo.parse_location(text)
        if point is None:
            raise field_error(
                "location",
                "location_not_found",
                "No coordinates inside Saudi Arabia were found in this text.",
            )
        return point
    if data.get("lat") is not None and data.get("lng") is not None:
        lat, lng = float(data["lat"]), float(data["lng"])
        if not geo.inside_ksa(lat, lng):
            raise field_error(
                "lat", "outside_ksa", "These coordinates are outside Saudi Arabia."
            )
        return geo.Point(lat, lng)
    if data.get("easting") is not None and data.get("northing") is not None:
        easting, northing = float(data["easting"]), float(data["northing"])
        if not geo.utm_plausible(easting, northing):
            raise field_error(
                "easting",
                "utm_invalid",
                "Easting has 6 digits and Northing 7, in UTM zone 37.",
            )
        lat, lng = geo.from_utm(easting, northing)
        if not geo.inside_ksa(lat, lng):
            raise field_error(
                "easting", "outside_ksa", "These coordinates are outside Saudi Arabia."
            )
        return geo.Point(lat, lng)
    return None


def _check_deed_file(actor: User, file: StoredFile) -> None:
    if file.kind not in DEED_KINDS or file.created_by_id != actor.pk:
        raise field_error(
            "deed_file", "file_not_usable", "Upload the deed as a PDF or an image."
        )


@transaction.atomic
def register(
    actor: User,
    data: Mapping[str, Any],
    *,
    client_uuid: Any = None,
    inbox_item: InboxItem | None = None,
    request: HttpLike = None,
) -> tuple[SoilProject, bool]:
    """A new soil project with its MG number. Sending the same `client_uuid`
    again returns the first one."""

    def create() -> SoilProject:
        is_trial = bool(data.get("is_trial", False))
        customer = _customer(actor, data, request)
        project = SoilProject(
            mg=_next_mg(is_trial),
            customer=customer,
            is_trial=is_trial,
            client_uuid=client_uuid,
            created_by=actor,
            inbox_item=inbox_item,
            stage=Stage.AGREEMENT,
        )
        for name in PROJECT_FIELDS:
            if name in data:
                setattr(project, name, data[name])
        usual = customer.usual_office
        if "office" not in data and usual is not None and not usual.is_archived:
            project.office = usual
        if project.office is not None and project.office.is_archived:
            raise field_error(
                "office", "archived", "This record is archived. Restore it first."
            )
        project.city = project.city or DEFAULT_CITY
        _apply_location(project, data)
        deed: StoredFile | None = data.get("deed_file")
        if deed is not None:
            _check_deed_file(actor, deed)
            project.deed_file = deed
        project.save()
        workflow.record_event(project, None, Stage.AGREEMENT, "agreed", actor)
        audit.record(
            "soil.project.created",
            actor=actor,
            request=request,
            target=project,
            after={**_snapshot(project), "is_trial": is_trial},
            meta={"inbox_item": inbox_item.pk} if inbox_item else None,
        )
        _pipeline(actor, project, request)
        return project

    return idempotency.create_once(SoilProject, client_uuid, create)


def _pipeline(actor: User, project: SoilProject, request: HttpLike) -> None:
    """The automatic steps after registration (spec §6.1, 20 §4.4)."""
    workflow.move(actor, project, Stage.REGISTRATION, system=True)
    project.refresh_from_db()
    if project.deed_file_id:
        log(project, LogLevel.OK, "أرفق الصك في الصك والمستندات")
    if project.lat is not None:
        log(project, LogLevel.OK, _location_line(project))
    else:
        log(project, LogLevel.WARN, "لا يوجد لوكيشن للموقع: يضاف من ملف المشروع")
    plot = _find_or_create_plot(actor, project, request)
    if plot is not None:
        project.plot = plot
        if not project.is_trial:
            project.project = master.create_project(
                actor,
                {
                    "name": f"دراسة تربة {project.mg}",
                    "customer": project.customer,
                    "office": project.office,
                    "plot": plot,
                    "district": project.district,
                },
                request=request,
            )
        project.save(update_fields=["plot", "project", "updated_at"])
        others = SoilProject.objects.filter(plot=plot).exclude(pk=project.pk)
        if plot.approved_at is not None:
            log(
                project,
                LogLevel.OK,
                "القطعة موجودة في سجل القطع (معتمدة)، فما تحتاج اعتماد جديد",
            )
        else:
            if others.exists():
                log(
                    project,
                    LogLevel.WARN,
                    "نفس القطعة بانتظار الاعتماد في مشروع آخر، "
                    "واعتماد واحد يكفي للمشروعين",
                )
            _ask_plot_approval(project, plot, actor)
            log(project, LogLevel.OK, "وصل تنبيه ومهمة لاعتماد حدود القطعة")
    else:
        log(project, LogLevel.WARN, "لا توجد بيانات القطعة (المخطط ورقم القطعة)")
    if project.is_big:
        log(
            project,
            LogLevel.WARN,
            "مشروع كبير: يدخل التوزيع بعد اعتماد عرض السعر والعقد",
        )
        return
    workflow.move(actor, project, Stage.SCHEDULING, system=True)
    project.refresh_from_db()
    enter_dispatch(actor, project)


def enter_dispatch(actor: User | None, project: SoilProject) -> None:
    """The payment gate, then a stop on tomorrow's board."""
    if project.stage != Stage.SCHEDULING:
        return
    if not project.is_paid_for_dispatch:
        lab.raise_alert(
            "soil",
            "bad",
            f"مشروع جديد بدون سداد — {project.mg} — لا يدخل التوزيع قبل السداد",
            key=unpaid_key(project),
            record=project,
        )
        log(
            project,
            LogLevel.BAD,
            "لم يدخل التوزيع: غير مسدد، ولا يخرج الحفار قبل السداد",
        )
        return
    lab.resolve_alerts(unpaid_key(project))
    dispatch.place_new(actor, project)


@transaction.atomic
def update_project(
    actor: User,
    project: SoilProject,
    data: Mapping[str, Any],
    *,
    request: HttpLike = None,
) -> SoilProject:
    """Edits the request's details. A payment that opens the gate sends the
    project to tomorrow's board."""
    project = SoilProject.objects.select_for_update().get(pk=project.pk)
    before = _snapshot(project)
    was_paid = project.is_paid_for_dispatch
    for name in PROJECT_FIELDS:
        if name in data:
            setattr(project, name, data[name])
    office = project.office
    if office is not None and office.is_archived and office.pk != before["office"]:
        raise field_error(
            "office", "archived", "This record is archived. Restore it first."
        )
    project.save()
    after = _snapshot(project)
    changed = {k: v for k, v in after.items() if before.get(k) != v}
    if changed:
        audit.record(
            "soil.project.updated",
            actor=actor,
            request=request,
            target=project,
            before={k: before[k] for k in changed},
            after=changed,
        )
    if not was_paid and project.is_paid_for_dispatch:
        log(project, LogLevel.OK, f"سُجّل السداد — {who(actor)}")
        enter_dispatch(actor, project)
    return project


@transaction.atomic
def advance_big(
    actor: User, project: SoilProject, *, request: HttpLike = None
) -> SoilProject:
    """A big project's quotation and contract are agreed: open its file (2→3)."""
    workflow.move(actor, project, Stage.SCHEDULING, request=request)
    project.refresh_from_db()
    enter_dispatch(actor, project)
    return project


@transaction.atomic
def convert_inbox(
    actor: User,
    item: InboxItem,
    data: Mapping[str, Any],
    *,
    request: HttpLike = None,
) -> SoilProject:
    """«اعتماد وفتح الملف»: the message becomes a soil project (P5 deferred)."""
    item = lab.lock_open_item(item)
    values = dict(data)
    values.setdefault("is_trial", item.is_trial)
    project, _created = register(actor, values, inbox_item=item, request=request)
    lab.close_converted(actor, item, customer=project.customer, request=request)
    return project


# Location, deed and plot (P6-T03) ------------------------------------------------


@transaction.atomic
def set_location(
    actor: User,
    project: SoilProject,
    data: Mapping[str, Any],
    *,
    request: HttpLike = None,
) -> SoilProject:
    project = SoilProject.objects.select_for_update().get(pk=project.pk)
    point = resolve_point(data)
    if point is None:
        raise field_error("location", "required", "Give a map link or coordinates.")
    before = {"lat": str(project.lat), "lng": str(project.lng)}
    project.lat = Decimal(f"{point.lat:.6f}")
    project.lng = Decimal(f"{point.lng:.6f}")
    project.location_approximate = point.approximate
    project.save(update_fields=["lat", "lng", "location_approximate", "updated_at"])
    log(project, LogLevel.OK, _location_line(project))
    plot = project.plot
    if plot is not None and plot.lat is None and plot.approved_at is None:
        master.update_plot(
            actor, plot, {"lat": project.lat, "lng": project.lng}, request=request
        )
    audit.record(
        "soil.location.set",
        actor=actor,
        request=request,
        target=project,
        before=before,
        after={
            "lat": str(project.lat),
            "lng": str(project.lng),
            "approximate": point.approximate,
        },
    )
    return project


@transaction.atomic
def attach_deed(
    actor: User, project: SoilProject, file: StoredFile, *, request: HttpLike = None
) -> SoilProject:
    _check_deed_file(actor, file)
    project = SoilProject.objects.select_for_update().get(pk=project.pk)
    previous = project.deed_file_id
    project.deed_file = file
    project.deed_reading = {}
    project.save(update_fields=["deed_file", "deed_reading", "updated_at"])
    log(project, LogLevel.OK, "أرفق الصك في الصك والمستندات")
    audit.record(
        "soil.deed.attached",
        actor=actor,
        request=request,
        target=project,
        before={"file": str(previous) if previous else None},
        after={"file": str(file.pk)},
    )
    return project


def read_deed(
    actor: User, project: SoilProject, *, request: HttpLike = None
) -> SoilProject:
    """Claude reads the deed (D-011). Staff confirm it before it is used. The
    call runs outside any transaction, so a slow answer holds no lock."""
    if project.deed_file is None:
        raise DeedMissing()
    reading = ai.read_deed(project.deed_file, actor, request=request)
    with transaction.atomic():
        project = SoilProject.objects.select_for_update().get(pk=project.pk)
        project.deed_reading = reading
        project.save(update_fields=["deed_reading", "updated_at"])
        where = (
            f"{reading.get('district') or '—'} — مخطط {reading.get('plan') or '—'}"
            f" — قطعة {reading.get('plot') or '—'}"
        )
        if reading.get("area"):
            where += f" — {reading['area']} م²"
        log(project, LogLevel.OK, f"قرأ الصك بالذكاء الاصطناعي: {where}")
        audit.record(
            "soil.deed.read",
            actor=actor,
            request=request,
            target=project,
            meta={"filled": sorted(k for k, v in reading.items() if v)},
        )
    return project


def _area(text: str) -> Decimal | None:
    try:
        value = Decimal(text.replace(",", ""))
    except (InvalidOperation, AttributeError):
        return None
    return value if value > 0 else None


@transaction.atomic
def confirm_deed(
    actor: User,
    project: SoilProject,
    values: Mapping[str, str],
    *,
    request: HttpLike = None,
) -> SoilProject:
    """Staff confirm (and correct) the deed fields. Empty place fields of the
    project are filled; an unapproved plot gets the deed number and area."""
    project = SoilProject.objects.select_for_update().get(pk=project.pk)
    if project.deed_file_id is None:
        raise DeedMissing()
    confirmed = {
        name: ai.scrub_ids(str(values.get(name, "")).strip()) for name in ai.DEED_FIELDS
    }
    project.deed_confirmed = confirmed
    project.deed_confirmed_at = timezone.now()
    project.deed_confirmed_by = actor
    for field, name in (("district", "district"), ("plan", "plan")):
        if not getattr(project, field) and confirmed[name]:
            setattr(project, field, confirmed[name][:100])
    if not project.plot_number and confirmed["plot"]:
        project.plot_number = confirmed["plot"][:50]
    project.save()
    plot = project.plot
    if plot is not None and plot.approved_at is None:
        changes: dict[str, Any] = {}
        if not plot.deed_number and confirmed["deed_number"]:
            changes["deed_number"] = confirmed["deed_number"][:64]
            changes["id_type"] = Plot.IdType.DEED
        area = _area(confirmed["area"])
        if plot.area_m2 is None and area is not None:
            changes["area_m2"] = area
        if changes:
            master.update_plot(actor, plot, changes, request=request)
    log(project, LogLevel.OK, f"راجع {who(actor)} بيانات الصك واعتمدها")
    audit.record(
        "soil.deed.confirmed",
        actor=actor,
        request=request,
        target=project,
        meta={"filled": sorted(k for k, v in confirmed.items() if v)},
    )
    return project


@transaction.atomic
def link_plot(
    actor: User, project: SoilProject, *, request: HttpLike = None
) -> SoilProject:
    """Finds or registers the plot from the project's plan and plot number."""
    project = SoilProject.objects.select_for_update().get(pk=project.pk)
    plot = _find_or_create_plot(actor, project, request)
    if plot is None:
        raise field_error(
            "plot_number", "invalid_plot", "Enter a plan with its number, and a plot."
        )
    if project.plot_id != plot.pk:
        project.plot = plot
        project.save(update_fields=["plot", "updated_at"])
        if project.project is not None and project.project.plot_id is None:
            master.update_project(actor, project.project, {"plot": plot})
        audit.record(
            "soil.plot.linked",
            actor=actor,
            request=request,
            target=project,
            after={"plot": plot.pk},
        )
    if plot.approved_at is None:
        _ask_plot_approval(project, plot, actor)
    return project


@transaction.atomic
def approve_plot(
    actor: User, project: SoilProject, *, request: HttpLike = None
) -> SoilProject:
    """Approves the plot for every project on it (one approval covers all)."""
    if project.plot is None:
        raise PlotMissing()
    plot = master.approve_plot(actor, project.plot, request=request)
    lab.resolve_alerts(plot_key_for_alert(plot))
    for other in SoilProject.objects.filter(plot=plot):
        lab.close_tasks_for(other, PLOT_STAGE)
        log(
            other,
            LogLevel.OK,
            f"اعتمد {who(actor)} حدود القطعة وحفظت في سجل القطع",
        )
    return project


@transaction.atomic
def return_plot(
    actor: User, project: SoilProject, *, reason: str, request: HttpLike = None
) -> SoilProject:
    """«رجّعها للتصحيح»: a correction task for registration; the plot stays
    unapproved."""
    if project.plot is None:
        raise PlotMissing()
    reason = reason.strip()
    lab.open_task(
        PLOT_FIX_TASK,
        f"تصحيح حدود القطعة — {project.mg}: {reason}",
        audience="lab.soil.register",
        link=project,
        stage="plot_fix",
        due=timezone.localdate(),
        from_user=actor,
    )
    log(project, LogLevel.WARN, f"رجّعها {who(actor)} للتصحيح: {reason}")
    audit.record(
        "soil.plot.returned",
        actor=actor,
        request=request,
        target=project,
        meta={"reason": reason},
    )
    return project


def utm_of(project: SoilProject) -> tuple[float, float] | None:
    if project.lat is None or project.lng is None:
        return None
    return geo.to_utm(float(project.lat), float(project.lng))


def unpaid_waiting() -> list[SoilProject]:
    """Projects at scheduling that the payment gate keeps off the board."""
    projects = SoilProject.objects.filter(stage=Stage.SCHEDULING).exclude(
        pay_status__in=[PayStatus.PAID, PayStatus.DEFERRED]
    )
    return [
        p for p in projects.select_related("customer") if not p.is_paid_for_dispatch
    ]


def remove_trial_calculations(content_type: ContentType, ids: list[str]) -> int:
    """Deletes the settlement sets owned by trial soil projects (D-126), which
    the project's own delete does not reach (they are linked generically)."""
    if content_type.model_class() is not SoilProject:
        return 0
    owned = CalculationSet.objects.filter(
        owner_type=content_type, owner_id__in=[int(pk) for pk in ids]
    )
    count, _rows = owned.delete()
    return count
