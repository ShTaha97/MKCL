"""Compaction, from the request to the F08 report (Phase 10; D-146, D-147).

register → mark paid (a contract's request is paid «ضمن العقد») → assign a
technician → the technician's record and points with photos → send for
checking (once; resending is harmless) → check or return with a reason →
final approval by `lab.final_approve`. Every step writes a log line, the audit
trail and typed tasks. Contracts are per point or per trip; a trip contract
with a sample test creates its linked sample «ضمن العقد».
"""

import datetime
import uuid
from collections.abc import Mapping, Sequence
from decimal import Decimal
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
from apps.lab import services as lab

from . import rules
from .errors import NotYours, PhotoLimit, Unpaid, WrongState, field_error
from .models import (
    CompactionContract,
    CompactionEvent,
    CompactionPoint,
    CompactionRequest,
    ContractType,
    PayStatus,
    PointPhoto,
    State,
    Template,
)

HttpLike = HttpRequest | Request | None

MANAGE = "lab.compaction.manage"
FINAL = "lab.final_approve"
MONEY = "lab.money.view"
READERS = (MANAGE, FINAL)

# Typed tasks (D-123), by the step that closes them.
TEST_TASK = "compaction.test"
CHECK_TASK = "compaction.check"
FINAL_TASK = "compaction.final_approval"
TASK_KINDS = (TEST_TASK, CHECK_TASK, FINAL_TASK)

SYSTEM = "النظام"
COUNTER = "MGFD"
SAMPLE_ORIGIN = "compaction_contract"
# The contract's material → the samples app's type (subgrade/subbase are soil).
SAMPLE_TYPES = {"subgrade": "soil", "subbase": "soil", "abc": "abc"}


def who(user: User | None) -> str:
    if user is None:
        return SYSTEM
    return user.display_name or user.username


def _log(row: CompactionRequest, text: str, actor: User | None = None) -> None:
    CompactionEvent.objects.create(request=row, text=text[:500], actor=actor)


def _today() -> datetime.date:
    return timezone.localdate()


def _number(is_trial: bool) -> str:
    if is_trial:
        return trial.trial_number("TEST")
    return f"MGFD-{counters.allocate(COUNTER)}"


def _lock(row: CompactionRequest, *states: str) -> CompactionRequest:
    locked = CompactionRequest.objects.select_for_update().get(pk=row.pk)
    if states and locked.state not in states:
        raise WrongState()
    return locked


def _snapshot(row: CompactionRequest) -> dict[str, Any]:
    return {
        "state": row.state,
        "pay_status": row.pay_status,
        "technician": row.technician_id,
        "urgent": row.urgent,
    }


def _task(
    kind: str,
    text: str,
    row: CompactionRequest,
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
        link=row,
        stage=stage,
        due=_today(),
        from_user=actor,
    )


def _text(data: Mapping[str, Any], name: str, limit: int = 200) -> str:
    return str(data.get(name) or "").strip()[:limit]


# Results ------------------------------------------------------------------------------


def point_results(
    row: CompactionRequest, points: Sequence[CompactionPoint] | None = None
) -> list[tuple[CompactionPoint, rules.PointResult]]:
    found = list(points if points is not None else row.points.all())
    return [
        (point, rules.point_result(point.wet, point.wc, row.mdd, row.required))
        for point in found
    ]


def site_result(row: CompactionRequest) -> str:
    return rules.site_result(result for _p, result in point_results(row))


def missing(row: CompactionRequest) -> list[str]:
    points = [
        rules.PointInput(point.wet, point.wc, point.photos.count())
        for point in row.points.all()
    ]
    return rules.missing(row.mdd, points)


# Contracts ----------------------------------------------------------------------------


def _contract_snapshot(contract: CompactionContract) -> dict[str, Any]:
    return {
        "ctype": contract.ctype,
        "customer": contract.customer_id,
        "includes_sample": contract.includes_sample,
        "sample_type": contract.sample_type,
        "includes_level": contract.includes_level,
        "sample_code": contract.sample_code,
    }


def _create_linked_sample(actor: User, contract: CompactionContract) -> None:
    """The trip contract's sample test, «ضمن العقد» (D-147 #2)."""
    from apps.samples import services as samples

    sample = samples.create_sample(
        customer=contract.customer,
        sample_type=SAMPLE_TYPES[contract.sample_type],
        tests=None,
        pay_status="contract",
        origin=SAMPLE_ORIGIN,
        origin_ref=contract.number,
        created_by=actor,
        is_trial=contract.is_trial,
    )
    contract.sample_id = sample.pk
    contract.sample_code = sample.code


@transaction.atomic
def create_contract(
    actor: User,
    data: Mapping[str, Any],
    *,
    client_uuid: uuid.UUID | None = None,
    request: HttpLike = None,
) -> tuple[CompactionContract, bool]:
    def create() -> CompactionContract:
        is_trial = bool(data.get("is_trial", False))
        ctype = str(data.get("ctype") or ContractType.POINT)
        is_trip = ctype == ContractType.TRIP
        includes_sample = is_trip and bool(data.get("includes_sample", False))
        sample_type = str(data.get("sample_type") or "")
        if includes_sample and not sample_type:
            raise field_error("sample_type", "required", "Choose the sample type.")
        contract = CompactionContract(
            number=_number(is_trial),
            is_trial=is_trial,
            client_uuid=client_uuid,
            customer=data["customer"],
            project=data.get("project"),
            project_text=_text(data, "project_text"),
            plot_number=_text(data, "plot_number", 50),
            ctype=ctype,
            point_price=None if is_trip else data.get("point_price"),
            points=0 if is_trip else int(data.get("points") or 0),
            value=data.get("value") if is_trip else None,
            trips=data.get("trips") if is_trip else None,
            paid_amount=data.get("paid_amount") or Decimal(0),
            includes_sample=includes_sample,
            sample_type=sample_type if includes_sample else "",
            includes_level=is_trip and bool(data.get("includes_level", False)),
            note=_text(data, "note", 500),
            created_by=actor,
        )
        contract.save()
        if contract.includes_sample:
            _create_linked_sample(actor, contract)
            contract.save()
        audit.record(
            "compaction.contract.created",
            actor=actor,
            request=request,
            target=contract,
            after={**_contract_snapshot(contract), "is_trial": is_trial},
        )
        return contract

    return idempotency.create_once(CompactionContract, client_uuid, create)


@transaction.atomic
def link_receipt(
    actor: User,
    contract: CompactionContract,
    receipt: Any,
    *,
    request: HttpLike = None,
) -> CompactionContract:
    """«استلام منسوب ضمن العقد»: the receipt's payment becomes «ضمن العقد»."""
    from apps.receipts import services as receipts
    from apps.receipts.models import PayStatus as ReceiptPay

    contract = CompactionContract.objects.select_for_update().get(pk=contract.pk)
    if not contract.includes_level:
        raise field_error(
            "receipt", "compaction_no_level", "The contract has no level receipt."
        )
    if contract.receipt_id is not None and contract.receipt_id != receipt.pk:
        raise field_error(
            "receipt", "compaction_level_taken", "The contract's receipt is linked."
        )
    taken = CompactionContract.objects.filter(receipt=receipt).exclude(pk=contract.pk)
    if taken.exists():
        raise field_error(
            "receipt", "compaction_level_taken", "The receipt has a contract."
        )
    if not receipts.may_set_payment(actor):
        raise PermissionDenied()
    receipts.set_payment(actor, receipt, ReceiptPay.CONTRACT, request=request)
    contract.receipt = receipt
    contract.save()
    audit.record(
        "compaction.contract.receipt_linked",
        actor=actor,
        request=request,
        target=contract,
        after={"receipt": receipt.pk},
    )
    return contract


# Requests -----------------------------------------------------------------------------


@transaction.atomic
def register(
    actor: User,
    data: Mapping[str, Any],
    *,
    client_uuid: uuid.UUID | None = None,
    request: HttpLike = None,
) -> tuple[CompactionRequest, bool]:
    """A new request (MGFD-n). A contract's request is paid «ضمن العقد»."""

    def create() -> CompactionRequest:
        is_trial = bool(data.get("is_trial", False))
        contract: CompactionContract | None = data.get("contract")
        template = str(data.get("template") or Template.GENERAL)
        layer, material = rules.template_defaults(template)
        customer = data.get("customer") or (contract.customer if contract else None)
        if customer is None:
            raise field_error("customer", "required", "Choose the client.")
        required = int(data.get("required") or rules.DEFAULT_REQUIRED)
        if required not in rules.REQUIRED_CHOICES:
            raise field_error("required", "invalid_choice", "Choose 90, 95, 98 or 100.")
        row = CompactionRequest(
            number=_number(is_trial),
            is_trial=is_trial,
            client_uuid=client_uuid,
            contract=contract,
            template=template,
            source=str(data.get("source") or "ext"),
            customer=customer,
            project=data.get("project"),
            project_text=_text(data, "project_text"),
            address=_text(data, "address", 300),
            plot_number=_text(data, "plot_number", 50),
            permit=bool(data.get("permit", False)),
            permit_no=_text(data, "permit_no", 50),
            road_no=_text(data, "road_no", 50),
            road_len=_text(data, "road_len", 50),
            station=_text(data, "station", 50),
            road_width=_text(data, "road_width", 50),
            required=required,
            layer_thk=layer,
            material=material,
            test_date=_today(),
            urgent=bool(data.get("urgent", False)),
            note=_text(data, "note", 500),
            created_by=actor,
        )
        if contract is not None:
            row.pay_status = PayStatus.CONTRACT
            row.state = State.PAID
        row.save()
        _log(row, "سُجّل الطلب", actor)
        if contract is not None:
            _log(row, f"ضمن العقد {contract.number}", actor)
        audit.record(
            "compaction.request.created",
            actor=actor,
            request=request,
            target=row,
            after={**_snapshot(row), "is_trial": is_trial},
        )
        return row

    return idempotency.create_once(CompactionRequest, client_uuid, create)


def may_set_payment(user: User) -> bool:
    codes = codes_for(user)
    return MONEY in codes and MANAGE in codes


@transaction.atomic
def set_payment(
    actor: User, row: CompactionRequest, pay_status: str, *, request: HttpLike = None
) -> CompactionRequest:
    """«تحديد كمدفوع»: paying a new request moves it to distribution."""
    if not may_set_payment(actor):
        raise PermissionDenied()
    row = _lock(row)
    if row.pay_status == pay_status:
        return row
    before = _snapshot(row)
    row.pay_status = pay_status
    if row.state == State.NEW and row.is_paid:
        row.state = State.PAID
    elif row.state == State.PAID and not row.is_paid:
        row.state = State.NEW
    row.save()
    _log(row, f"السداد: {PayStatus(pay_status).label}", actor)
    audit.record(
        "compaction.request.paid",
        actor=actor,
        request=request,
        target=row,
        before=before,
        after=_snapshot(row),
    )
    return row


def technicians() -> QuerySet[User]:
    """Active holders of `lab.compaction.manage` (the old field team)."""
    return (
        User.objects.filter(
            is_active=True,
            roles__permissions__code=MANAGE,
            roles__permissions__is_active=True,
        )
        .distinct()
        .order_by("display_name", "username")
    )


@transaction.atomic
def assign(
    actor: User,
    row: CompactionRequest,
    technician: User,
    *,
    urgent: bool | None = None,
    request: HttpLike = None,
) -> CompactionRequest:
    """Only a paid request (or one «ضمن العقد») is handed out."""
    row = _lock(row, State.NEW, State.PAID, State.ASSIGNED)
    if not row.is_paid:
        raise Unpaid()
    if not technicians().filter(pk=technician.pk).exists():
        raise field_error(
            "technician", "compaction_not_technician", "Choose a compaction technician."
        )
    before = _snapshot(row)
    previous = row.technician_id
    row.technician = technician
    row.state = State.ASSIGNED
    if urgent is not None:
        row.urgent = urgent
    row.save()
    _log(row, f"وُزّع على {who(technician)}", actor)
    if previous is not None and previous != technician.pk:
        lab.close_tasks_for(row, "test")
    urgent_text = "⚡ مستعجل — " if row.urgent else ""
    _task(
        TEST_TASK,
        f"{urgent_text}اختبار دمك — {row.number} ({row.customer.name})",
        row,
        "test",
        actor=actor,
        assignee=technician,
    )
    audit.record(
        "compaction.request.assigned",
        actor=actor,
        request=request,
        target=row,
        before=before,
        after=_snapshot(row),
    )
    return row


def my_tests(user: User) -> QuerySet[CompactionRequest]:
    return (
        CompactionRequest.objects.filter(technician=user, state=State.ASSIGNED)
        .select_related("customer")
        .order_by("-urgent", "created_at", "pk")
    )


# The technician's entry ---------------------------------------------------------------


def _own(actor: User, row: CompactionRequest) -> CompactionRequest:
    row = _lock(row)
    if row.technician_id != actor.pk:
        raise NotYours()
    if row.state != State.ASSIGNED:
        raise WrongState()
    return row


RECORD_FIELDS = ("mdd", "omc", "layer_thk", "material", "test_location", "test_date")
POINT_FIELDS = ("label", "wc", "wet", "note")


@transaction.atomic
def save_entry(
    actor: User,
    row: CompactionRequest,
    data: Mapping[str, Any],
    *,
    request: HttpLike = None,
) -> CompactionRequest:
    """The record fields and the listed points (by id); others stay as they are."""
    row = _own(actor, row)
    for name in RECORD_FIELDS:
        if name in data:
            setattr(row, name, data[name])
    row.save()
    by_id = {point.pk: point for point in row.points.all()}
    for item in data.get("points") or []:
        point = by_id.get(int(item["id"]))
        if point is None:
            raise field_error("points", "not_found", "Refresh the points.")
        for name in POINT_FIELDS:
            if name in item:
                setattr(point, name, item[name])
        point.save()
    audit.record(
        "compaction.entry.saved",
        actor=actor,
        request=request,
        target=row,
        after={"mdd": str(row.mdd), "points": len(by_id)},
    )
    return row


@transaction.atomic
def add_point(
    actor: User, row: CompactionRequest, *, request: HttpLike = None
) -> CompactionPoint:
    row = _own(actor, row)
    last = row.points.order_by("-order").first()
    order = (last.order if last else 0) + 1
    return CompactionPoint.objects.create(request=row, order=order, label=str(order))


@transaction.atomic
def delete_point(
    actor: User, row: CompactionRequest, point: CompactionPoint
) -> CompactionRequest:
    row = _own(actor, row)
    point.delete()
    return row


@transaction.atomic
def add_photo(
    actor: User,
    row: CompactionRequest,
    point: CompactionPoint,
    stored: StoredFile,
    *,
    client_uuid: uuid.UUID | None = None,
    request: HttpLike = None,
) -> PointPhoto:
    if client_uuid is not None:
        sent = PointPhoto.objects.filter(client_uuid=client_uuid).first()
        if sent is not None:
            return sent
    row = _own(actor, row)
    if stored.kind != FileKind.IMAGE or stored.created_by_id != actor.pk:
        raise field_error("file", "file_not_usable", "Upload a photo first.")
    if point.photos.count() >= rules.MAX_PHOTOS:
        raise PhotoLimit()

    def create() -> PointPhoto:
        return PointPhoto.objects.create(
            point=point, file=stored, client_uuid=client_uuid, created_by=actor
        )

    photo, _created = idempotency.create_once(PointPhoto, client_uuid, create)
    return photo


@transaction.atomic
def delete_photo(actor: User, row: CompactionRequest, photo: PointPhoto) -> None:
    _own(actor, row)
    photo.delete()


@transaction.atomic
def send(
    actor: User,
    row: CompactionRequest,
    *,
    client_uuid: uuid.UUID | None = None,
    request: HttpLike = None,
) -> CompactionRequest:
    """«إرسال للتشييك»: only a complete entry. Resending the same UUID is harmless."""
    if client_uuid is not None:
        sent = CompactionRequest.objects.filter(sent_uuid=client_uuid).first()
        if sent is not None:
            return sent
    row = _own(actor, row)
    gaps = missing(row)
    if gaps:
        raise field_error("entry", "compaction_incomplete", ", ".join(gaps))
    row.state = State.REVIEW
    row.sent_uuid = client_uuid
    row.sent_at = timezone.now()
    row.return_reason = ""
    row.save()
    result = site_result(row)
    _log(row, f"أرسل الفني للتشييك — {rules.RESULT_LABELS.get(result, '')}", actor)
    lab.close_tasks_for(row, "test")
    _task(
        CHECK_TASK,
        f"تشييك تقرير دمك — {row.number}",
        row,
        "check",
        actor=actor,
        audience=MANAGE,
    )
    audit.record(
        "compaction.request.sent",
        actor=actor,
        request=request,
        target=row,
        after={"result": result},
    )
    return row


# Checking and approval ----------------------------------------------------------------


@transaction.atomic
def check(
    actor: User, row: CompactionRequest, *, request: HttpLike = None
) -> CompactionRequest:
    """«تشييك واعتماد»: to the final approver."""
    row = _lock(row, State.REVIEW)
    row.state = State.DECIDED
    row.checked_at = timezone.now()
    row.checked_by = actor
    row.save()
    _log(row, "شُيّك واعتُمد — بانتظار الاعتماد النهائي", actor)
    lab.close_tasks_for(row, "check")
    _task(
        FINAL_TASK,
        f"اعتماد نهائي — تقرير دمك — {row.number}",
        row,
        "final",
        actor=actor,
        audience=FINAL,
    )
    audit.record("compaction.request.checked", actor=actor, request=request, target=row)
    return row


@transaction.atomic
def return_request(
    actor: User, row: CompactionRequest, reason: str, *, request: HttpLike = None
) -> CompactionRequest:
    """At checking: back to the technician. At final approval: back to checking."""
    reason = reason.strip()[:500]
    if not reason:
        raise field_error("reason", "compaction_reason_required", "Write the reason.")
    row = _lock(row, State.REVIEW, State.DECIDED)
    codes = codes_for(actor)
    before = _snapshot(row)
    if row.state == State.REVIEW:
        if MANAGE not in codes:
            raise PermissionDenied()
        row.state = State.ASSIGNED
        row.sent_uuid = None
        lab.close_tasks_for(row, "check")
        technician = row.technician
        if technician is not None:
            _task(
                TEST_TASK,
                f"إعادة تقرير دمك — {row.number}: {reason}",
                row,
                "test",
                actor=actor,
                assignee=technician,
            )
        _log(row, f"أُعيد للفني: {reason}", actor)
    else:
        if FINAL not in codes:
            raise PermissionDenied()
        row.state = State.REVIEW
        row.checked_at = None
        row.checked_by = None
        lab.close_tasks_for(row, "final")
        _task(
            CHECK_TASK,
            f"أُعيد تقرير دمك {row.number} للتشييك: {reason}",
            row,
            "check",
            actor=actor,
            audience=MANAGE,
        )
        _log(row, f"أُعيد للتشييك: {reason}", actor)
    row.return_reason = reason
    row.save()
    audit.record(
        "compaction.request.returned",
        actor=actor,
        request=request,
        target=row,
        before=before,
        after=_snapshot(row),
        meta={"reason": reason},
    )
    return row


@transaction.atomic
def approve(
    actor: User, row: CompactionRequest, *, request: HttpLike = None
) -> CompactionRequest:
    """«اعتماد نهائي»: the report loses its «مسودة» watermark (D-147 #3)."""
    row = _lock(row, State.DECIDED)
    row.state = State.APPROVED
    row.approved_at = timezone.now()
    row.approved_by = actor
    row.save()
    _log(row, "اعتُمد نهائيًا وصدر التقرير", actor)
    lab.close_tasks_for(row)
    audit.record(
        "compaction.request.approved",
        actor=actor,
        request=request,
        target=row,
        after={"result": site_result(row)},
    )
    return row


def may_read(user: User, row: CompactionRequest) -> bool:
    return not codes_for(user).isdisjoint(READERS)


# The F08 report -----------------------------------------------------------------------


def _n(value: Decimal | None, places: int) -> str:
    if value is None:
        return ""
    return f"{value:.{places}f}"


def report(row: CompactionRequest) -> dict[str, Any]:
    """Everything the print page needs: the first 6 points, ≥ 5 columns."""
    results = point_results(row)[: rules.REPORT_POINTS]
    columns = max(rules.REPORT_COLUMNS, len(results))
    points: list[dict[str, Any]] = []
    for index in range(columns):
        if index < len(results):
            point, result = results[index]
            passed = result.passed
            points.append(
                {
                    "label": point.label or str(index + 1),
                    "wc": _n(point.wc, 1),
                    "wet": _n(point.wet, 3),
                    "dry": _n(result.dry, 3),
                    "mdd": _n(row.mdd, 3),
                    "pct": _n(result.pct, 1),
                    "required": str(row.required),
                    "result": "" if passed is None else ("PASS" if passed else "FAIL"),
                }
            )
        else:
            points.append(
                dict.fromkeys(
                    ("label", "wc", "wet", "dry", "mdd", "pct", "required", "result"),
                    "",
                )
            )
    result_key = rules.site_result(result for _p, result in results)
    approved = row.state == State.APPROVED
    return {
        "number": row.number,
        "template": row.template,
        "customer_code": row.customer.code,
        "client_name": row.customer.name,
        "project": row.project_text or (row.project.name if row.project else ""),
        "address": row.address,
        "plot_number": row.plot_number,
        "permit_no": row.permit_no,
        "road_no": row.road_no,
        "station": row.station,
        "road_width": row.road_width,
        "test_date": row.test_date,
        "test_location": row.test_location,
        "layer_thk": row.layer_thk,
        "material": row.material,
        "surface": row.surface,
        "mdd": _n(row.mdd, 3),
        "omc": _n(row.omc, 1),
        "required": row.required,
        "points": points,
        "result": result_key,
        "result_label": rules.RESULT_LABELS.get(result_key, ""),
        "tested_by": who(row.technician) if row.technician else "",
        "checked_by": who(row.checked_by) if row.checked_by else "",
        "approved_by": who(row.approved_by) if row.approved_by else "",
        "approved": approved,
        "is_trial": row.is_trial,
        "watermark": "تجريبي" if row.is_trial else ("" if approved else "مسودة"),
    }


def final_queue() -> QuerySet[CompactionRequest]:
    return CompactionRequest.objects.filter(state=State.DECIDED).order_by(
        "checked_at", "pk"
    )
