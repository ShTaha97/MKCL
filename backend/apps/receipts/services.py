"""Level receipts, from the request to the letter (Phase 8; D-015, D-143).

register → (confirm the typed summary) → board and assign → the technician's
visit (offline-safe) → comparison → automatic «لا مانع» or the distributor's
decision → final approval or return → letter. Payment changes at any time and
is audited. Every step writes a log line, the audit trail and typed tasks.
"""

import datetime
import re
import secrets
import uuid
from collections.abc import Mapping
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.db.models import Q, QuerySet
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
from apps.lab.models import AlertLevel

from . import rules
from .errors import (
    NoMismatch,
    NoRecommendations,
    NotYourVisit,
    ReceiptApproved,
    RecheckNotAllowed,
    SummaryUnconfirmed,
    WrongState,
    field_error,
)
from .models import (
    Base,
    Decision,
    Kind,
    LevelReceipt,
    PastSummary,
    PayStatus,
    PhotoSlot,
    ReceiptEvent,
    ReceiptNote,
    ReceiptPhoto,
    ReceiptVisit,
    Source,
    State,
)

HttpLike = HttpRequest | Request | None

VIEW = "lab.receipts.view"
REGISTER = "lab.receipts.register"
MANAGE = "lab.receipts.manage"
PERFORM = "lab.receipts.perform"
FINAL = "lab.final_approve"
MONEY = "lab.money.view"
FINANCE = "lab.finance.manage"
READERS = (VIEW, REGISTER, MANAGE, FINAL)

# Typed tasks (D-123), by the step that closes them.
NEW_TASK = "receipts.new_request"
VISIT_TASK = "receipts.visit"
DECIDE_TASK = "receipts.decide"
FINAL_TASK = "receipts.final_approval"
NOTE_TASK = "receipts.note"
TASK_KINDS = (NEW_TASK, VISIT_TASK, DECIDE_TASK, FINAL_TASK, NOTE_TASK)

SYSTEM = "النظام"
TOKEN_BYTES = 10
MORNING_CARD = "receipts.morning"
_MG = re.compile(r"^MG\s*-?\s*", re.IGNORECASE)


# Small helpers ------------------------------------------------------------------------


def who(user: User | None) -> str:
    if user is None:
        return SYSTEM
    return user.display_name or user.username


def _log(receipt: LevelReceipt, text: str, actor: User | None = None) -> None:
    ReceiptEvent.objects.create(receipt=receipt, text=text[:500], actor=actor)


def _codes(user: User) -> frozenset[str]:
    return codes_for(user)


def _today() -> datetime.date:
    return timezone.localdate()


def _lock(receipt: LevelReceipt, *states: str) -> LevelReceipt:
    locked = LevelReceipt.objects.select_for_update().get(pk=receipt.pk)
    if states and locked.state not in states:
        if locked.state == State.APPROVED:
            raise ReceiptApproved()
        raise WrongState()
    return locked


def _snapshot(receipt: LevelReceipt) -> dict[str, Any]:
    return {
        "state": receipt.state,
        "kind": receipt.kind,
        "technician": receipt.technician_id,
        "visit_date": receipt.visit_date.isoformat(),
        "urgent": receipt.urgent,
        "decision": receipt.decision,
        "pay_status": receipt.pay_status,
        "base": receipt.base,
    }


def _task(
    kind: str,
    text: str,
    receipt: LevelReceipt,
    stage: str,
    *,
    actor: User | None,
    assignee: User | None = None,
    audience: str = "",
) -> None:
    lab.open_task(
        kind,
        text[:500],
        assignee=assignee,
        audience=audience,
        link=receipt,
        stage=stage,
        due=_today(),
        from_user=actor,
    )


def _day(receipt: LevelReceipt) -> str:
    return rules.day_text(receipt.visit_date, _today())


def _settings() -> dict[str, Any]:
    return labsettings.all_values()


def new_token() -> str:
    """A fresh 80-bit token, unique among receipts, soil and barcode reports."""
    from apps.barcode.models import Report
    from apps.soil.models import SoilReport

    while True:
        token = secrets.token_hex(TOKEN_BYTES)
        taken = (
            LevelReceipt.objects.filter(token=token).exists()
            or SoilReport.objects.filter(token=token).exists()
            or Report.objects.filter(token=token).exists()
        )
        if not taken:
            return token


def _numbers(is_trial: bool) -> tuple[str, str]:
    """(RC-n, MGDL-n) from the real counters, or trial numbers (D-126)."""
    if is_trial:
        return trial.trial_number("RC9"), trial.trial_number("TEST")
    request = counters.allocate("RC")
    letter = counters.allocate("MGDL")
    return f"RC-{request:04d}", f"MGDL-{letter:06d}"


def due_date(now: datetime.datetime | None = None) -> datetime.date:
    """The visit day of a request made now (the working-day rule, D-143 #7)."""
    values = _settings()
    return rules.due_date(
        timezone.localtime(now or timezone.now()),
        cutoff_hour=int(values["receipts.cutoff_hour"]),
        skip_friday=bool(values["receipts.skip_friday"]),
    )


def normalise_mg(raw: str) -> str:
    """«1234», «mg 1234», «MG-1234» → «MG-1234» (the old form's rule)."""
    text = to_latin_digits(raw).strip().upper()
    text = _MG.sub("MG-", text)
    if text[:1].isdigit():
        text = f"MG-{text}"
    return text


# Registration -------------------------------------------------------------------------


def _resolve_kind(kind: str, base: str) -> str:
    """«منسوب» (level, soil or rock) follows the summary's base."""
    if kind in ("level", Kind.SOIL, Kind.ROCK):
        return Kind.ROCK if base == Base.ROCK else Kind.SOIL
    return kind


def _positive(data: Mapping[str, Any], name: str) -> Decimal:
    value = data.get(name)
    if value is None or Decimal(value) <= 0:
        raise field_error(name, "min_value", "Enter a number above zero.")
    return Decimal(value)


def _required_text(data: Mapping[str, Any], name: str) -> str:
    value = str(data.get(name) or "").strip()
    if not value:
        raise field_error(name, "required", "This field is required.")
    return value


def _from_project(receipt: LevelReceipt, data: Mapping[str, Any]) -> None:
    project = data.get("soil_project")
    if project is None:
        raise field_error("soil_project", "required", "Choose the soil project.")
    recs = getattr(project, "recommendations", None)
    if recs is None:
        raise NoRecommendations()
    receipt.soil_project = project
    receipt.customer = project.customer
    receipt.project = project.project
    receipt.mg = project.mg
    receipt.report_ref = project.mg
    receipt.client_name = project.customer.name
    receipt.phone = str(data.get("phone") or "") or project.customer.mobile
    receipt.plot_number = project.plot_number
    receipt.plan = project.plan
    receipt.district = project.district
    receipt.depth = recs.depth
    receipt.bearing = recs.bearing
    receipt.base = recs.base


def _from_past(receipt: LevelReceipt, data: Mapping[str, Any]) -> None:
    past: PastSummary | None = data.get("past_summary")
    if past is None:
        raise field_error("past_summary", "required", "Choose the past project.")
    receipt.past_summary = past
    receipt.mg = past.mg
    receipt.report_ref = past.mg
    receipt.client_name = past.client_name
    receipt.phone = str(data.get("phone") or "")
    receipt.plot_number = past.plot_number
    receipt.plan = past.plan
    receipt.district = past.district
    receipt.depth = past.depth
    receipt.bearing = past.bearing
    receipt.base = past.base


def _typed(receipt: LevelReceipt, data: Mapping[str, Any], actor: User) -> None:
    """An external or manual summary, typed from the report."""
    if receipt.source == Source.MANUAL:
        receipt.mg = normalise_mg(_required_text(data, "mg"))
        receipt.report_ref = receipt.mg
    else:
        receipt.report_ref = str(data.get("report_ref") or "").strip()
        receipt.office_name = str(data.get("office_name") or "").strip()
    receipt.client_name = _required_text(data, "client_name")
    receipt.phone = str(data.get("phone") or "").strip()
    receipt.plot_number = _required_text(data, "plot_number")
    receipt.plan = str(data.get("plan") or "").strip()
    receipt.district = _required_text(data, "district")
    receipt.depth = _positive(data, "depth")
    receipt.bearing = _positive(data, "bearing")
    receipt.base = str(data.get("base") or Base.SOIL)
    receipt.customer = data.get("customer")
    # Typed by the distributor or a final approver: no confirmation needed.
    receipt.summary_confirmed = not _codes(actor).isdisjoint({MANAGE, FINAL})


def _keep_manual_summary(receipt: LevelReceipt, actor: User) -> None:
    """A manual MG's summary joins the past projects, as in the old form."""
    if receipt.is_trial or PastSummary.objects.filter(mg=receipt.mg).exists():
        return
    PastSummary.objects.create(
        mg=receipt.mg,
        client_name=receipt.client_name,
        plot_number=receipt.plot_number,
        plan=receipt.plan,
        district=receipt.district,
        depth=receipt.depth,
        bearing=receipt.bearing,
        base=receipt.base,
        note=receipt.note,
        created_by=actor,
        updated_by=actor,
    )
    _log(receipt, "أُضيف ملخصه لقائمة المشاريع السابقة (إدخال يدوي)", actor)


@transaction.atomic
def register(
    actor: User,
    data: Mapping[str, Any],
    *,
    client_uuid: uuid.UUID | None = None,
    request: HttpLike = None,
) -> tuple[LevelReceipt, bool]:
    """A new request with its RC and MGDL numbers. Resending the same
    `client_uuid` returns the first one."""

    def create() -> LevelReceipt:
        is_trial = bool(data.get("is_trial", False))
        receipt = LevelReceipt(
            source=data["source"],
            is_trial=is_trial,
            client_uuid=client_uuid,
            created_by=actor,
            pay_status=data.get("pay_status") or PayStatus.UNPAID,
            note=str(data.get("note") or "").strip(),
        )
        if receipt.source == Source.PROJECT:
            _from_project(receipt, data)
        elif receipt.source == Source.PAST:
            _from_past(receipt, data)
        else:
            _typed(receipt, data, actor)
        receipt.kind = _resolve_kind(str(data.get("kind") or "level"), receipt.base)
        receipt.title = int(data.get("title") or rules.guess_title(receipt.client_name))
        receipt.number, receipt.letter_number = _numbers(is_trial)
        receipt.token = new_token()
        receipt.visit_date = _today() if is_trial else due_date()
        receipt.save()
        _log(receipt, "سُجّل الطلب", actor)
        if receipt.note:
            _log(receipt, f"ملاحظة: {receipt.note}", actor)
        if receipt.source == Source.MANUAL:
            _keep_manual_summary(receipt, actor)
        audit.record(
            "receipts.receipt.created",
            actor=actor,
            request=request,
            target=receipt,
            after={**_snapshot(receipt), "is_trial": is_trial},
        )
        if MANAGE not in _codes(actor):
            _task(
                NEW_TASK,
                f"طلب استلام جديد من {who(actor)} {receipt.letter_number} — "
                f"{receipt.client_name} — {receipt.district} — {_day(receipt)}",
                receipt,
                "new",
                actor=actor,
                audience=MANAGE,
            )
        return receipt

    return idempotency.create_once(LevelReceipt, client_uuid, create)


@transaction.atomic
def update(
    actor: User,
    receipt: LevelReceipt,
    data: Mapping[str, Any],
    *,
    request: HttpLike = None,
) -> LevelReceipt:
    """Title, phone, note and the external report, until the letter is approved."""
    receipt = _lock(receipt, State.NEW, State.ASSIGNED, State.VISITED, State.DECIDED)
    before = {
        "title": receipt.title,
        "phone": receipt.phone,
        "note": receipt.note,
        "external_file": receipt.external_file_id,
    }
    for name in ("title", "phone", "note"):
        if name in data:
            setattr(receipt, name, data[name])
    stored: StoredFile | None = data.get("external_file")
    if stored is not None and stored.pk != receipt.external_file_id:
        if stored.created_by_id != actor.pk or stored.kind not in (
            FileKind.PDF,
            FileKind.IMAGE,
        ):
            raise field_error("external_file", "file_not_usable", "Upload it again.")
        receipt.external_file = stored
        _log(receipt, "رُفع تقرير المكتب الآخر", actor)
    after = {
        "title": receipt.title,
        "phone": receipt.phone,
        "note": receipt.note,
        "external_file": receipt.external_file_id,
    }
    if after != before:
        receipt.save()
        audit.record(
            "receipts.receipt.updated",
            actor=actor,
            request=request,
            target=receipt,
            before=before,
            after=after,
        )
    return receipt


@transaction.atomic
def confirm_summary(
    actor: User, receipt: LevelReceipt, *, request: HttpLike = None
) -> LevelReceipt:
    receipt = _lock(receipt, State.NEW, State.ASSIGNED)
    if not receipt.summary_confirmed:
        receipt.summary_confirmed = True
        receipt.summary_confirmed_at = timezone.now()
        receipt.summary_confirmed_by = actor
        receipt.save()
        _log(receipt, "أُكّد الملخص", actor)
        audit.record(
            "receipts.summary.confirmed", actor=actor, request=request, target=receipt
        )
    return receipt


# The board ----------------------------------------------------------------------------


def technicians() -> QuerySet[User]:
    """Active people whose roles give the technician screen (D-143 #4).

    Holders of `lab.receipts.manage` (the distributor, the lab manager, whose
    role holds every lab code) are not technicians: they hand the visits out.
    """
    distributors = User.objects.filter(
        roles__permissions__code=MANAGE, roles__permissions__is_active=True
    ).values("pk")
    return (
        User.objects.filter(
            is_active=True,
            roles__permissions__code=PERFORM,
            roles__permissions__is_active=True,
        )
        .exclude(pk__in=distributors)
        .distinct()
        .order_by("display_name", "username")
    )


def open_receipts() -> QuerySet[LevelReceipt]:
    return LevelReceipt.objects.filter(
        state__in=(State.NEW, State.ASSIGNED)
    ).select_related("technician")


def suggestions() -> dict[int, User]:
    """The suggested technician of each open, confirmed, unassigned request."""
    techs = list(technicians())
    by_pk = {tech.pk: tech for tech in techs}
    rows = list(open_receipts().order_by("created_at", "pk"))
    items = [
        rules.BoardItem(row.pk, row.visit_date, row.district)
        for row in rows
        if row.state == State.NEW and row.summary_confirmed
    ]
    assigned = [
        (row.technician_id, row.visit_date, row.district)
        for row in rows
        if row.state == State.ASSIGNED and row.technician_id in by_pk
    ]
    chosen = rules.suggest(items, assigned, [tech.pk for tech in techs])
    return {int(str(key)): by_pk[pk] for key, pk in chosen.items()}


def board() -> dict[str, Any]:
    """The distribution board: today, tomorrow and every day with open requests."""
    today = _today()
    rows = list(open_receipts().order_by("-urgent", "district", "pk"))
    days = sorted(
        {today, today + datetime.timedelta(days=1), *(row.visit_date for row in rows)}
    )
    return {
        "today": today,
        "technicians": [{"id": tech.pk, "name": who(tech)} for tech in technicians()],
        "days": [
            {"day": day, "receipts": [row for row in rows if row.visit_date == day]}
            for day in days
        ],
    }


def lookup(raw: str) -> dict[str, Any]:
    """The new form's live lookup by MG: a soil project (with or without its
    recommendations), else a past project, else nothing."""
    from apps.soil.models import SoilProject

    mg = normalise_mg(raw)
    empty: dict[str, Any] = {
        "found": "none",
        "mg": mg,
        "soil_project": None,
        "past_summary": None,
        "client_name": "",
        "plot_number": "",
        "plan": "",
        "district": "",
        "depth": None,
        "bearing": None,
        "base": None,
        "suggested_title": 1,
    }
    project = (
        SoilProject.objects.select_related("customer").filter(mg=mg).first()
        if mg
        else None
    )
    if project is not None:
        recs = getattr(project, "recommendations", None)
        found = {
            **empty,
            "found": "project" if recs else "project_no_recommendations",
            "soil_project": project.pk,
            "client_name": project.customer.name,
            "plot_number": project.plot_number,
            "plan": project.plan,
            "district": project.district,
            "suggested_title": rules.guess_title(project.customer.name),
        }
        if recs is not None:
            found.update(depth=recs.depth, bearing=recs.bearing, base=recs.base)
        return found
    past = PastSummary.objects.filter(mg=mg).first() if mg else None
    if past is None:
        return empty
    return {
        **empty,
        "found": "past",
        "past_summary": past.pk,
        "client_name": past.client_name,
        "plot_number": past.plot_number,
        "plan": past.plan,
        "district": past.district,
        "depth": past.depth,
        "bearing": past.bearing,
        "base": past.base,
        "suggested_title": rules.guess_title(past.client_name),
    }


def _assign(
    actor: User,
    receipt: LevelReceipt,
    technician: User | None,
    request: HttpLike,
) -> LevelReceipt:
    receipt = _lock(receipt, State.NEW, State.ASSIGNED)
    if technician is not None:
        if not receipt.summary_confirmed:
            raise SummaryUnconfirmed()
        if not technicians().filter(pk=technician.pk).exists():
            raise field_error(
                "technician", "not_a_technician", "Choose a receipt technician."
            )
    before = _snapshot(receipt)
    previous = receipt.technician_id
    receipt.technician = technician
    receipt.state = State.ASSIGNED if technician else State.NEW
    receipt.save()
    _log(receipt, f"وُزّع على {who(technician)}" if technician else "أُلغي التوزيع", actor)
    if previous is not None:
        lab.close_tasks_for(receipt, "visit")
    if technician is not None:
        lab.close_tasks_for(receipt, "new")
        urgent = "⚡ مستعجل — " if receipt.urgent else ""
        _task(
            VISIT_TASK,
            f"{urgent}استلام {receipt.letter_number} — {who(technician)} — "
            f"{receipt.client_name} — {receipt.district} — {_day(receipt)}",
            receipt,
            "visit",
            actor=actor,
            assignee=technician,
        )
    audit.record(
        "receipts.receipt.assigned",
        actor=actor,
        request=request,
        target=receipt,
        before=before,
        after=_snapshot(receipt),
    )
    return receipt


@transaction.atomic
def assign(
    actor: User,
    receipt: LevelReceipt,
    technician: User | None,
    *,
    request: HttpLike = None,
) -> LevelReceipt:
    return _assign(actor, receipt, technician, request)


@transaction.atomic
def apply_suggestions(
    actor: User, *, day: datetime.date | None = None, request: HttpLike = None
) -> int:
    """«اعتماد التوزيع المقترح»: assigns every suggestion (of one day, if given)."""
    count = 0
    for pk, technician in suggestions().items():
        receipt = LevelReceipt.objects.get(pk=pk)
        if day is not None and receipt.visit_date != day:
            continue
        _assign(actor, receipt, technician, request)
        count += 1
    return count


@transaction.atomic
def schedule(
    actor: User,
    receipt: LevelReceipt,
    *,
    day: datetime.date | None = None,
    today_reason: str = "",
    urgent: bool | None = None,
    request: HttpLike = None,
) -> LevelReceipt:
    """Pick a day, move to today with a reason («استثناء»), or toggle urgent."""
    receipt = _lock(receipt, State.NEW, State.ASSIGNED)
    before = _snapshot(receipt)
    exception = receipt.exception_reason
    today = _today()
    if today_reason.strip():
        if receipt.visit_date <= today:
            raise field_error(
                "today_reason", "already_today", "The visit is not in the future."
            )
        reason = today_reason.strip()[:300]
        moved_from = receipt.visit_date
        receipt.exception_from = moved_from
        receipt.exception_reason = reason
        receipt.exception_at = timezone.now()
        receipt.exception_by = actor
        receipt.visit_date = today
        _log(
            receipt,
            f"استثناء — نُقل لليوم من {rules.day_text(moved_from, today)}: {reason}",
            actor,
        )
        if receipt.technician is not None:
            lab.close_tasks_for(receipt, "visit")
            _task(
                VISIT_TASK,
                f"⚡ استثناء اليوم — {receipt.letter_number} — "
                f"{who(receipt.technician)} — {receipt.client_name} — "
                f"{receipt.district}",
                receipt,
                "visit",
                actor=actor,
                assignee=receipt.technician,
            )
    elif day is not None and day != receipt.visit_date:
        receipt.visit_date = day
        _log(receipt, f"نُقل الموعد إلى {day.isoformat()}", actor)
    if urgent is not None and urgent != receipt.urgent:
        receipt.urgent = urgent
        _log(receipt, "مستعجل" if urgent else "أُلغي الاستعجال", actor)
    after = {**_snapshot(receipt), "exception": receipt.exception_reason}
    if after != {**before, "exception": exception}:
        receipt.save()
        audit.record(
            "receipts.receipt.scheduled",
            actor=actor,
            request=request,
            target=receipt,
            before=before,
            after=_snapshot(receipt),
            meta={"exception": receipt.exception_reason} if today_reason else None,
        )
    return receipt


def my_visits(user: User) -> QuerySet[LevelReceipt]:
    """The technician's visits for today and the late ones (D-143 #4)."""
    return (
        LevelReceipt.objects.filter(
            technician=user, state=State.ASSIGNED, visit_date__lte=_today()
        )
        .select_related("soil_project")
        .prefetch_related("photos")
        .order_by("-urgent", "visit_date", "district", "pk")
    )


# The visit ----------------------------------------------------------------------------


def _own_visit(actor: User, receipt: LevelReceipt) -> LevelReceipt:
    receipt = _lock(receipt)
    if receipt.technician_id != actor.pk:
        raise NotYourVisit()
    if receipt.state != State.ASSIGNED:
        raise WrongState()
    return receipt


@transaction.atomic
def add_photo(
    actor: User,
    receipt: LevelReceipt,
    slot: str,
    stored: StoredFile,
    *,
    client_uuid: uuid.UUID | None = None,
    request: HttpLike = None,
) -> ReceiptPhoto:
    """A visit photo; a new one replaces the slot's earlier photo."""
    if client_uuid is not None:
        sent = ReceiptPhoto.objects.filter(client_uuid=client_uuid).first()
        if sent is not None:
            return sent
    receipt = _own_visit(actor, receipt)
    if stored.kind != FileKind.IMAGE or stored.created_by_id != actor.pk:
        raise field_error("file", "file_not_usable", "Upload a photo first.")

    def create() -> ReceiptPhoto:
        receipt.photos.filter(slot=slot).delete()
        photo = ReceiptPhoto.objects.create(
            receipt=receipt,
            slot=slot,
            file=stored,
            client_uuid=client_uuid,
            created_by=actor,
        )
        audit.record(
            "receipts.visit.photo",
            actor=actor,
            request=request,
            target=receipt,
            meta={"slot": slot, "file": str(stored.pk)},
        )
        return photo

    photo, _created = idempotency.create_once(ReceiptPhoto, client_uuid, create)
    return photo


def _readings(
    kind: str, data: Mapping[str, Any]
) -> tuple[list[Decimal], Decimal | None]:
    """The 4 readings (> 0; ≥ 0 after replacement) and the pit level."""
    try:
        values = [Decimal(data["readings"][d]) for d in rules.DIRECTIONS]
        pit = data.get("pit_level")
        pit_level = Decimal(pit) if pit is not None else None
    except (KeyError, TypeError, ArithmeticError):
        raise field_error(
            "readings", "readings_invalid", "Enter the four readings."
        ) from None
    if kind == Kind.REPL:
        good = all(v >= 0 for v in values) and pit_level is not None and pit_level > 0
    else:
        good = all(v > 0 for v in values)
        pit_level = None
    if not good:
        raise field_error("readings", "readings_invalid", "Enter the four readings.")
    return values, pit_level


def _missing_photos(receipt: LevelReceipt) -> list[str]:
    taken = set(receipt.photos.values_list("slot", flat=True))
    required = int(labsettings.value("receipts.photos_required"))
    if len(taken) >= required:
        return []
    return [str(slot.label) for slot in PhotoSlot if slot.value not in taken]


def evaluate(receipt: LevelReceipt, visit: ReceiptVisit) -> None:
    """Stores the comparison, the mismatch and the spread flag on the request."""
    values = _settings()
    found = rules.compare(
        receipt.kind,
        float(receipt.depth),
        float(visit.level),
        after=float(visit.after) if visit.after is not None else None,
        bottom=visit.bottom,
        tolerance=float(values["receipts.tolerance_m"]),
    )
    receipt.comparison = found.key
    receipt.difference = Decimal(str(found.difference))
    receipt.danger = found.danger
    receipt.mismatch = rules.mismatch(receipt.kind, receipt.base, visit.bottom)
    receipt.wide = rules.is_wide(
        float(visit.spread), float(values["receipts.max_spread_m"])
    )


def _comparison(receipt: LevelReceipt) -> rules.Comparison | None:
    if not receipt.comparison or receipt.difference is None:
        return None
    return rules.Comparison(
        receipt.comparison, float(receipt.difference), receipt.danger
    )


def _check_key(receipt: LevelReceipt) -> str:
    return f"receipts:check:{receipt.pk}"


@transaction.atomic
def submit_visit(
    actor: User,
    receipt: LevelReceipt,
    data: Mapping[str, Any],
    *,
    client_uuid: uuid.UUID | None = None,
    request: HttpLike = None,
) -> LevelReceipt:
    """«تسجيل الاستلام»: readings and photos, then the comparison and the
    automatic «لا مانع» when everything is clean. Resending is harmless."""
    if client_uuid is not None:
        sent = ReceiptVisit.objects.filter(client_uuid=client_uuid).first()
        if sent is not None:
            return LevelReceipt.objects.get(pk=sent.receipt_id)
    receipt = _own_visit(actor, receipt)
    values, pit_level = _readings(receipt.kind, data)
    missing = _missing_photos(receipt)
    if missing:
        raise field_error("photos", "photos_missing", "، ".join(missing))
    average, spread = rules.average_and_spread([float(v) for v in values])
    is_repl = receipt.kind == Kind.REPL
    visit = ReceiptVisit.objects.create(
        receipt=receipt,
        reading_n=values[0],
        reading_s=values[1],
        reading_e=values[2],
        reading_w=values[3],
        pit_level=pit_level,
        level=pit_level if is_repl and pit_level is not None else Decimal(str(average)),
        after=Decimal(str(average)) if is_repl else None,
        spread=Decimal(str(spread)),
        street=data["street"],
        bottom=data["bottom"],
        note=str(data.get("note") or "").strip()[:500],
        by=actor,
        client_uuid=client_uuid,
    )
    evaluate(receipt, visit)
    receipt.state = State.VISITED
    label = rules.COMPARISON_LABELS[receipt.comparison]
    readings = " / ".join(rules.n2(v) for v in values)
    line = (
        f"سجّل الفني الاستلام: {label} — القراءات {readings} — "
        f"المتوسط {rules.n2(average)}"
    )
    if receipt.wide:
        line += f" — فرق كبير {rules.n2(spread)} م"
    _log(receipt, line, actor)
    lab.close_tasks_for(receipt, "visit")
    if visit.note:
        ReceiptNote.objects.create(receipt=receipt, text=visit.note, author=actor)
    photos = receipt.photos.count()
    clean = rules.is_clean(
        _comparison(receipt),
        mismatched=receipt.mismatch,
        bottom=visit.bottom,
        wide=receipt.wide,
        photos=photos,
    )
    if clean:
        receipt.decision = Decision.NO_OBJECTION
        receipt.decision_auto = True
        receipt.decided_at = timezone.now()
        receipt.state = State.DECIDED
        _log(receipt, "مطابق — تجهّز الخطاب وأُرسل للاعتماد مباشرة")
        _final_task(receipt, None, "مطابق")
    else:
        _decision_task(receipt, actor)
    receipt.save()
    audit.record(
        "receipts.visit.submitted",
        actor=actor,
        request=request,
        target=receipt,
        after={
            "comparison": receipt.comparison,
            "difference": str(receipt.difference),
            "spread": str(visit.spread),
            "bottom": visit.bottom,
            "auto": clean,
        },
    )
    return receipt


def _decision_task(receipt: LevelReceipt, actor: User | None) -> None:
    if receipt.mismatch:
        reason = "نوع القاع مختلف عن التقرير"
    elif receipt.wide:
        spread = receipt.visit.spread
        reason = f"فرق كبير بين قراءات الجهات الأربع ({rules.n2(spread)} م)"
    else:
        reason = rules.COMPARISON_LABELS[receipt.comparison]
    warn = "⚠ " if receipt.danger or receipt.mismatch else ""
    text = (
        f"{warn}قرار استلام {receipt.letter_number} — {receipt.client_name} — {reason}"
    )
    _task(DECIDE_TASK, text, receipt, "decide", actor=actor, audience=MANAGE)
    if receipt.danger or receipt.mismatch or receipt.wide:
        lab.raise_alert(
            "levels",
            AlertLevel.BAD if receipt.danger else AlertLevel.WARN,
            text,
            key=_check_key(receipt),
            link=f"/receipts/{receipt.pk}",
            record=receipt,
        )


def _final_task(receipt: LevelReceipt, actor: User | None, verdict: str) -> None:
    pay = PayStatus(receipt.pay_status).label
    _task(
        FINAL_TASK,
        f"اعتماد خطاب استلام {receipt.letter_number} — {receipt.client_name} — "
        f"{verdict} — السداد: {pay}",
        receipt,
        "final",
        actor=actor,
        audience=FINAL,
    )


# The decision -------------------------------------------------------------------------


def letter_input(
    receipt: LevelReceipt, *, region: str | None = None, generated: bool = False
) -> rules.LetterInput:
    """The wording's inputs. `generated`: as before any decision or edit."""
    visit = getattr(receipt, "visit", None)
    return rules.LetterInput(
        kind=receipt.kind,
        plot=receipt.plot_number,
        plan=receipt.plan,
        district=receipt.district,
        report_ref=receipt.report_ref or receipt.mg,
        depth=receipt.depth,
        bearing=receipt.bearing,
        level=visit.level if visit else None,
        after=visit.after if visit else None,
        street=visit.street if visit else "",
        bottom=visit.bottom if visit else "",
        comparison=receipt.comparison or rules.MATCH,
        decision="" if generated else receipt.decision,
        reason="" if generated else receipt.decision_reason,
        custom_text="" if generated else receipt.letter_text,
        region=region if region is not None else _region(),
    )


def _region() -> str:
    region = str(labsettings.value("letters.region") or "").strip()
    return region or rules.DEFAULT_REGION


def _clean_text(text: str) -> str:
    lines = [line.strip() for line in text.replace("\r\n", "\n").split("\n")]
    return "\n".join(line for line in lines if line)


@transaction.atomic
def switch_base(
    actor: User, receipt: LevelReceipt, *, request: HttpLike = None
) -> LevelReceipt:
    """«اعتماد كـصخر/تربة»: the bottom differs from the report; the template and
    the wording follow the bottom."""
    receipt = _lock(receipt, State.VISITED)
    if not receipt.mismatch:
        raise NoMismatch()
    before = _snapshot(receipt)
    receipt.base = receipt.mismatch
    receipt.kind = Kind.ROCK if receipt.base == Base.ROCK else Kind.SOIL
    evaluate(receipt, receipt.visit)
    receipt.save()
    _log(
        receipt,
        f"اعتُمد التأسيس على {rules.BASE_LABELS[receipt.base]} بدل ما في التقرير",
        actor,
    )
    audit.record(
        "receipts.receipt.base_switched",
        actor=actor,
        request=request,
        target=receipt,
        before=before,
        after=_snapshot(receipt),
    )
    return receipt


@transaction.atomic
def decide(
    actor: User,
    receipt: LevelReceipt,
    decision: str,
    *,
    reason: str = "",
    letter_text: str = "",
    request: HttpLike = None,
) -> LevelReceipt:
    """The distributor's «لا مانع» / «يوجد مانع» (rdSave), with D-143 #6: a
    decision against the comparison needs edited wording."""
    receipt = _lock(receipt, State.VISITED)
    reason = reason.strip()[:500]
    if rules.reason_required(decision, receipt.danger) and not reason:
        raise field_error("reason", "receipt_reason_required", "Write the reason.")
    generated = rules.generated_body(letter_input(receipt, generated=True))
    text = _clean_text(letter_text)
    edited = bool(text) and text != _clean_text(generated)
    if rules.decision_differs(decision, receipt.comparison) and not edited:
        raise field_error(
            "letter_text",
            "letter_text_edit_required",
            "The decision differs from the comparison: edit the letter's wording.",
        )
    receipt.decision = decision
    receipt.decision_reason = reason
    receipt.decision_auto = False
    receipt.letter_text = text if edited else ""
    receipt.decided_at = timezone.now()
    receipt.decided_by = actor
    receipt.return_reason = ""
    receipt.state = State.DECIDED
    receipt.save()
    verdict = rules.DECISION_LABELS[decision]
    _log(receipt, verdict + (f" — {reason}" if reason else ""), actor)
    lab.close_tasks_for(receipt, "decide")
    lab.resolve_alerts(_check_key(receipt))
    _final_task(receipt, actor, verdict)
    audit.record(
        "receipts.receipt.decided",
        actor=actor,
        request=request,
        target=receipt,
        after={"decision": decision, "reason": reason, "edited": edited},
    )
    return receipt


# Final approval -----------------------------------------------------------------------


@transaction.atomic
def approve(
    actor: User, receipt: LevelReceipt, *, request: HttpLike = None
) -> LevelReceipt:
    """«اعتماد وإصدار الخطاب». Payment never blocks it (D-015)."""
    receipt = _lock(receipt, State.DECIDED)
    receipt.state = State.APPROVED
    receipt.approved_at = timezone.now()
    receipt.approved_by = actor
    receipt.save()
    _log(receipt, "اعتُمد وصدر الخطاب", actor)
    lab.close_tasks_for(receipt)
    lab.resolve_alerts(_check_key(receipt))
    audit.record(
        "receipts.receipt.approved",
        actor=actor,
        request=request,
        target=receipt,
        after={"paid": receipt.is_paid},
    )
    return receipt


@transaction.atomic
def return_to_distributor(
    actor: User, receipt: LevelReceipt, reason: str, *, request: HttpLike = None
) -> LevelReceipt:
    """«إعادة للمهندس»: back to visited; only the decision is cleared."""
    receipt = _lock(receipt, State.DECIDED)
    reason = reason.strip()[:500]
    if not reason:
        raise field_error("reason", "receipt_reason_required", "Write the reason.")
    before = {"decision": receipt.decision, "reason": receipt.decision_reason}
    receipt.state = State.VISITED
    receipt.return_reason = reason
    receipt.returned_at = timezone.now()
    receipt.returned_by = actor
    receipt.decision = ""
    receipt.decision_reason = ""
    receipt.decision_auto = False
    receipt.letter_text = ""
    receipt.decided_at = None
    receipt.decided_by = None
    receipt.save()
    _log(receipt, f"أُعيد للمهندس: {reason}", actor)
    lab.close_tasks_for(receipt, "final")
    _task(
        DECIDE_TASK,
        f"أعاد المدير التنفيذي {receipt.letter_number}: {reason}",
        receipt,
        "decide",
        actor=actor,
        audience=MANAGE,
    )
    audit.record(
        "receipts.receipt.returned",
        actor=actor,
        request=request,
        target=receipt,
        before=before,
        meta={"reason": reason},
    )
    return receipt


# Payment (D-015) ----------------------------------------------------------------------


def may_set_payment(user: User) -> bool:
    codes = _codes(user)
    return MONEY in codes and not codes.isdisjoint({REGISTER, FINANCE})


@transaction.atomic
def set_payment(
    actor: User, receipt: LevelReceipt, pay_status: str, *, request: HttpLike = None
) -> LevelReceipt:
    """Any time, also after approval; the clean letter needs approval and payment."""
    if not may_set_payment(actor):
        raise PermissionDenied()
    receipt = _lock(receipt)
    if receipt.pay_status == pay_status:
        return receipt
    before = receipt.pay_status
    receipt.pay_status = pay_status
    receipt.pay_changed_at = timezone.now()
    receipt.pay_changed_by = actor
    receipt.save()
    _log(receipt, f"السداد: {PayStatus(pay_status).label}", actor)
    audit.record(
        "receipts.receipt.payment",
        actor=actor,
        request=request,
        target=receipt,
        before={"pay_status": before},
        after={"pay_status": pay_status},
    )
    return receipt


# Re-receipt ---------------------------------------------------------------------------


def may_recheck(receipt: LevelReceipt) -> bool:
    """After an objection, or a dangerous visit past the decision; once."""
    if LevelReceipt.objects.filter(parent=receipt).exists():
        return False
    return receipt.decision == Decision.OBJECTION or (
        receipt.danger
        and receipt.state not in (State.NEW, State.ASSIGNED, State.VISITED)
    )


_COPIED = (
    "kind",
    "source",
    "soil_project",
    "past_summary",
    "customer",
    "project",
    "mg",
    "report_ref",
    "office_name",
    "external_file",
    "title",
    "client_name",
    "phone",
    "plot_number",
    "plan",
    "district",
    "depth",
    "bearing",
    "base",
    "summary_confirmed",
    "note",
    "pay_status",
    "is_trial",
)


@transaction.atomic
def recheck(
    actor: User, receipt: LevelReceipt, *, request: HttpLike = None
) -> LevelReceipt:
    """«طلب إعادة استلام»: a linked request with new numbers; the payment is
    copied (D-143 #7). A trial request's re-receipt is a trial too."""
    parent = _lock(receipt)
    if not may_recheck(parent):
        raise RecheckNotAllowed()
    child = LevelReceipt(parent=parent, created_by=actor)
    for name in _COPIED:
        setattr(child, name, getattr(parent, name))
    child.number, child.letter_number = _numbers(parent.is_trial)
    child.token = new_token()
    child.visit_date = _today() if parent.is_trial else due_date()
    child.save()
    _log(child, f"إعادة استلام للطلب {parent.letter_number}", actor)
    _log(parent, f"طُلبت إعادة الاستلام {child.letter_number}", actor)
    audit.record(
        "receipts.receipt.created",
        actor=actor,
        request=request,
        target=child,
        after={**_snapshot(child), "is_trial": child.is_trial},
        meta={"parent": parent.pk},
    )
    if MANAGE not in _codes(actor):
        _task(
            NEW_TASK,
            f"إعادة استلام {child.letter_number} — {child.client_name}",
            child,
            "new",
            actor=actor,
            audience=MANAGE,
        )
    return child


# Notes --------------------------------------------------------------------------------


def may_read(user: User, receipt: LevelReceipt) -> bool:
    """Readers see every request; a technician only the ones assigned to them."""
    if not _codes(user).isdisjoint(READERS):
        return True
    return PERFORM in _codes(user) and receipt.technician_id == user.pk


@transaction.atomic
def add_note(
    actor: User,
    receipt: LevelReceipt,
    text: str,
    *,
    client_uuid: uuid.UUID | None = None,
    request: HttpLike = None,
) -> ReceiptNote:
    text = text.strip()[:1000]
    if not text:
        raise field_error("text", "required", "Write the note.")

    def create() -> ReceiptNote:
        note = ReceiptNote.objects.create(
            receipt=receipt, text=text, author=actor, client_uuid=client_uuid
        )
        if receipt.technician_id == actor.pk:
            _task(
                NOTE_TASK,
                f"ملاحظة من {who(actor)} على {receipt.letter_number}: {text}",
                receipt,
                f"note:{note.pk}",
                actor=actor,
                audience=MANAGE,
            )
        elif receipt.technician is not None:
            _task(
                NOTE_TASK,
                f"رد على {receipt.letter_number} لـ {who(receipt.technician)}: {text}",
                receipt,
                f"note:{note.pk}",
                actor=actor,
                assignee=receipt.technician,
            )
        audit.record(
            "receipts.note.added",
            actor=actor,
            request=request,
            target=receipt,
            meta={"note": note.pk},
        )
        return note

    note, _created = idempotency.create_once(ReceiptNote, client_uuid, create)
    return note


# Past summaries (D-143 #5) ------------------------------------------------------------

PAST_FIELDS = (
    "mg",
    "client_name",
    "plot_number",
    "plan",
    "district",
    "depth",
    "bearing",
    "street",
    "base",
    "note",
)


def _past_snapshot(past: PastSummary) -> dict[str, Any]:
    return {name: str(getattr(past, name)) for name in PAST_FIELDS}


def search_past(query: str) -> QuerySet[PastSummary]:
    """oldFind: MG digits; «قطعة N»; else the client, the district or the plot."""
    rows = PastSummary.objects.all()
    text = to_latin_digits(query).strip()
    if not text:
        return rows
    plot = re.match(r"^قطع[ةه]\s*(\S+)", text)
    if plot:
        return rows.filter(plot_number=plot.group(1))
    if re.fullmatch(r"(MG\s*-?\s*)?\d+", text, re.IGNORECASE):
        digits = re.sub(r"\D", "", text)
        return rows.filter(mg__startswith=f"MG-{digits}")
    return rows.filter(
        Q(client_name__icontains=text)
        | Q(district__icontains=text)
        | Q(plot_number=text)
    )


@transaction.atomic
def save_past(
    actor: User,
    data: Mapping[str, Any],
    past: PastSummary | None = None,
    *,
    request: HttpLike = None,
) -> PastSummary:
    creating = past is None
    row = past or PastSummary(created_by=actor)
    before = None if creating else _past_snapshot(row)
    for name in PAST_FIELDS:
        if name in data:
            value = data[name]
            setattr(row, name, normalise_mg(value) if name == "mg" else value)
    if (
        PastSummary.objects.filter(mg=row.mg).exclude(pk=row.pk).exists()
        if row.pk
        else PastSummary.objects.filter(mg=row.mg).exists()
    ):
        raise field_error("mg", "unique", "A past project has this number.")
    row.updated_by = actor
    row.save()
    audit.record(
        "receipts.past.created" if creating else "receipts.past.updated",
        actor=actor,
        request=request,
        target=row,
        before=before,
        after=_past_snapshot(row),
    )
    return row


@transaction.atomic
def delete_past(actor: User, past: PastSummary, *, request: HttpLike = None) -> None:
    audit.record(
        "receipts.past.deleted",
        actor=actor,
        request=request,
        target=past,
        before=_past_snapshot(past),
    )
    past.delete()


# The letter ---------------------------------------------------------------------------


def letter_date(receipt: LevelReceipt) -> datetime.date:
    """The visit day (the request day before a visit), not the approval day."""
    visit = getattr(receipt, "visit", None)
    moment = visit.at if visit is not None else receipt.created_at
    return timezone.localdate(moment)


def letter(receipt: LevelReceipt) -> dict[str, Any]:
    """Everything the A4 print page needs; the QR only on the clean letter."""
    from apps.barcode.services import verify_url

    values = _settings()
    approved = receipt.state == State.APPROVED
    data = letter_input(receipt, region=_region())
    text = rules.letter_text(data)
    before, after = rules.TITLES[receipt.title]
    clean = receipt.is_clean
    phones = str(values["letters.phones"] or "").strip()
    return {
        "number": receipt.number,
        "letter_number": receipt.letter_number,
        "date": letter_date(receipt),
        "title": text.title,
        "addressee_prefix": before,
        "addressee_suffix": after,
        "client_name": receipt.client_name,
        "greeting": rules.GREETING,
        "paragraphs": rules.paragraphs(data),
        "closing": rules.CLOSING,
        "company_name": "شركة مجاز الخليج المحدودة",
        "company_short": "( MKCL)",
        "signatory_name": str(values["letters.manager_name"] or ""),
        "signatory_title": str(values["letters.manager_title"] or ""),
        "phones": phones,
        "watermark": rules.watermark(
            approved=approved, paid=receipt.is_paid, is_trial=receipt.is_trial
        ),
        "status": rules.letter_status(approved=approved, paid=receipt.is_paid),
        "is_trial": receipt.is_trial,
        "qr_url": verify_url(receipt.token) if clean else None,
        "assets": {name: f"/api/v1/receipts/assets/{name}/" for name in ASSETS},
    }


ASSETS: dict[str, tuple[str, str]] = {
    "letterhead": ("letterhead.jpg", "image/jpeg"),
    "signature": ("signature.png", "image/png"),
    "stamp": ("stamp.png", "image/png"),
}


# The morning card (lab «لوحة اليوم») --------------------------------------------------


def morning(user: User) -> list[dict[str, Any]]:
    """rcvMorning, for the distributor and the final approvers."""
    if _codes(user).isdisjoint({MANAGE, FINAL}):
        return []
    today = _today()
    open_rows = LevelReceipt.objects.filter(state__in=(State.NEW, State.ASSIGNED))
    data = {
        "today": open_rows.filter(visit_date=today).count(),
        "waiting_decision": LevelReceipt.objects.filter(state=State.VISITED).count(),
        "unassigned": LevelReceipt.objects.filter(state=State.NEW).count(),
        "late": open_rows.filter(visit_date__lt=today).count(),
        "waiting_final": LevelReceipt.objects.filter(state=State.DECIDED).count(),
    }
    return [{"kind": MORNING_CARD, "data": data}]


def final_queue() -> QuerySet[LevelReceipt]:
    return LevelReceipt.objects.filter(state=State.DECIDED).order_by("decided_at", "pk")
