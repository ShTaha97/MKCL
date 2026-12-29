"""Lab samples, from the request to «صدر» (Phase 9; D-147).

create → receive (photos) → assign each test (engineer) → upload each result →
issue (engineer). The state only moves forward and advances by itself: the
first assignment makes it «قيد الاختبار», the last result «بانتظار التشييك».
Other modules (compaction, Phase 10) call `create_sample`.
"""

import uuid
from collections.abc import Iterable, Mapping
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
from apps.core.text import search_key, to_latin_digits
from apps.lab import services as lab
from apps.master.models import Customer, Project

from . import rules
from .errors import NotReceived, WrongState, field_error
from .models import (
    Delivery,
    ExtraState,
    ExtraTestRequest,
    MaterialSource,
    PayStatus,
    ReceivedMode,
    Sample,
    SamplePhoto,
    SampleTest,
    SentBy,
    State,
)

HttpLike = HttpRequest | Request | None

MANAGE = "lab.samples.manage"
APPROVE = "lab.samples.approve"
READERS = (MANAGE, APPROVE)

# Typed tasks (D-123).
RECEIVE_TASK = "samples.receive"
TEST_TASK = "samples.test"
EXTRA_TASK = "samples.extra"
TASK_KINDS = (RECEIVE_TASK, TEST_TASK, EXTRA_TASK)

RESULT_KINDS = (FileKind.PDF, FileKind.IMAGE, FileKind.SHEET)


def _snapshot(sample: Sample) -> dict[str, Any]:
    return {
        "code": sample.code,
        "state": sample.state,
        "sample_type": sample.sample_type,
        "pay_status": sample.pay_status,
        "tests": [t.key for t in sample.tests.all()],
    }


def _lock(sample: Sample, *states: str) -> Sample:
    locked = Sample.objects.select_for_update().get(pk=sample.pk)
    if states and locked.state not in states:
        if locked.state == State.NEW:
            raise NotReceived()
        raise WrongState()
    return locked


def _clean_tests(sample_type: str, tests: Iterable[str] | None) -> list[str]:
    if sample_type not in rules.SAMPTYPE:
        raise field_error("sample_type", "invalid_choice", "Unknown sample type.")
    if tests is None:
        return list(rules.SAMPTYPE[sample_type].default)
    allowed = rules.allowed_tests(sample_type)
    chosen: list[str] = []
    for key in tests:
        if key not in allowed:
            raise field_error("tests", "invalid_choice", f"Unknown test: {key}")
        if key not in chosen:
            chosen.append(key)
    if not chosen:
        raise field_error("tests", "sample_tests_required", "Choose at least one test.")
    return chosen


def _numbers(sample_type: str, is_trial: bool) -> tuple[str, str, str]:
    """(code, request no., report no.). Trial samples use the trial counter."""
    if is_trial:
        return trial.trial_number("TEST"), "", ""
    code = counters.year_code(
        rules.SAMPTYPE[sample_type].prefix,
        counters.allocate(rules.counter_key(sample_type)),
    )
    request_no = str(counters.allocate("SAMPLE_REQ"))
    report_no = f"MKCL-{counters.allocate('SAMPLE_REPORT')}"
    return code, request_no, report_no


def _create(
    *,
    customer: Customer,
    sample_type: str,
    tests: Iterable[str] | None,
    pay_status: str,
    origin: str,
    origin_ref: str,
    created_by: User | None,
    is_trial: bool,
    details: Mapping[str, Any],
    client_uuid: uuid.UUID | None = None,
    request: HttpLike = None,
) -> Sample:
    keys = _clean_tests(sample_type, tests)
    if pay_status not in PayStatus.values:
        raise field_error("pay_status", "invalid_choice", "Unknown payment status.")
    code, request_no, report_no = _numbers(sample_type, is_trial)
    sample = Sample(
        code=code,
        request_no=request_no,
        report_no=report_no,
        sample_type=sample_type,
        customer=customer,
        pay_status=pay_status,
        origin=(origin or "request")[:20],
        origin_ref=(origin_ref or "")[:50],
        created_by=created_by,
        is_trial=is_trial,
        client_uuid=client_uuid,
        material=rules.SAMPTYPE[sample_type].label
        if sample_type != rules.SOIL
        else "SOIL",
    )
    for name, value in details.items():
        setattr(sample, name, value)
    sample.save()
    SampleTest.objects.bulk_create(SampleTest(sample=sample, key=k) for k in keys)
    audit.record(
        "samples.sample.created",
        actor=created_by,
        request=request,
        target=sample,
        after={**_snapshot(sample), "is_trial": is_trial, "origin": sample.origin},
    )
    lab.open_task(
        RECEIVE_TASK,
        f"استلام عينة — {sample.code} ({customer.name})"[:500],
        audience=APPROVE,
        link=sample,
        stage="receive",
        from_user=created_by,
    )
    return sample


@transaction.atomic
def create_sample(
    *,
    customer: Customer,
    sample_type: str,
    tests: list[str] | None,
    pay_status: str,
    origin: str,
    origin_ref: str,
    created_by: User | None,
    is_trial: bool = False,
) -> Sample:
    """A new sample for another module (e.g. a compaction trip contract).

    `tests=None` takes the type's default tests; `pay_status` is "unpaid",
    "paid" or "contract" («ضمن العقد»).
    """
    return _create(
        customer=customer,
        sample_type=sample_type,
        tests=tests,
        pay_status=pay_status,
        origin=origin,
        origin_ref=origin_ref,
        created_by=created_by,
        is_trial=is_trial,
        details={},
    )


_TEXT_FIELDS = (
    "project_text",
    "material",
    "quantity",
    "sampled_by",
    "location",
    "transport",
    "phone",
)


def _details(data: Mapping[str, Any]) -> dict[str, Any]:
    found: dict[str, Any] = {}
    for name in _TEXT_FIELDS:
        value = str(data.get(name) or "").strip()
        if value:
            found[name] = value
    delivery = data.get("delivery") or Delivery.SENT
    found["delivery"] = delivery
    found["material_source"] = data.get("material_source") or MaterialSource.EXCAVATED
    found["sent_by"] = (
        (data.get("sent_by") or SentBy.NONE) if delivery == Delivery.SENT else ""
    )
    if delivery != Delivery.TAKEN:
        found.pop("sampled_by", None)
    if data.get("sampled_at"):
        found["sampled_at"] = data["sampled_at"]
    project = data.get("project")
    if isinstance(project, Project):
        found["project"] = project
    return found


@transaction.atomic
def register(
    actor: User,
    data: Mapping[str, Any],
    *,
    client_uuid: uuid.UUID | None = None,
    request: HttpLike = None,
) -> tuple[Sample, bool]:
    """The new-sample form. Resending the same `client_uuid` returns the first."""

    def create() -> Sample:
        return _create(
            customer=data["customer"],
            sample_type=str(data["sample_type"]),
            tests=list(data.get("tests") or []),
            pay_status=str(data.get("pay_status") or PayStatus.UNPAID),
            origin="request",
            origin_ref="",
            created_by=actor,
            is_trial=bool(data.get("is_trial", False)),
            details=_details(data),
            client_uuid=client_uuid,
            request=request,
        )

    return idempotency.create_once(Sample, client_uuid, create)


# Reading -------------------------------------------------------------------------


def may_read(user: User) -> bool:
    return bool(set(READERS) & codes_for(user))


def may_approve(user: User) -> bool:
    return APPROVE in codes_for(user)


def search(queryset: QuerySet[Sample], text: str) -> QuerySet[Sample]:
    text = to_latin_digits(text).strip()
    if not text:
        return queryset
    key = search_key(text)
    return queryset.filter(
        Q(code__icontains=text)
        | Q(customer__name_key__contains=key)
        | Q(project_text__icontains=text)
    )


def my_tests(user: User) -> QuerySet[Sample]:
    return Sample.objects.filter(tests__assignee=user, tests__done=False).distinct()


def testers() -> QuerySet[User]:
    """Who may be given a test: active users holding the samples right."""
    ids = [u.pk for u in lab.lab_members() if MANAGE in codes_for(u)]
    return User.objects.filter(pk__in=ids).order_by("display_name", "username")


# Workflow ------------------------------------------------------------------------


def _require(user: User, code: str) -> None:
    if code not in codes_for(user):
        raise PermissionDenied()


@transaction.atomic
def receive(
    actor: User,
    sample: Sample,
    *,
    mode: str,
    photos: list[StoredFile],
    request: HttpLike = None,
) -> Sample:
    """Lab receipt: at least 1 photo (client brought it) or 2 (technician)."""
    sample = _lock(sample, State.NEW)
    if mode not in (ReceivedMode.CLIENT, ReceivedMode.TECH):
        raise field_error("mode", "invalid_choice", "Choose who brought the sample.")
    unique = list({p.pk: p for p in photos}.values())
    for stored in unique:
        if stored.kind != FileKind.IMAGE or stored.created_by_id != actor.pk:
            raise field_error("photos", "file_not_usable", "Upload a photo first.")
    if len(unique) < rules.min_photos(mode):
        raise field_error("photos", "sample_photos_missing", "Add the receipt photos.")
    for stored in unique:
        SamplePhoto.objects.create(sample=sample, file=stored, created_by=actor)
    sample.state = State.IN_LAB
    sample.received_by = actor
    sample.received_mode = mode
    sample.received_on = timezone.localdate()
    sample.save(update_fields=["state", "received_by", "received_mode", "received_on"])
    lab.close_tasks_for(sample, "receive")
    audit.record(
        "samples.sample.received",
        actor=actor,
        request=request,
        target=sample,
        after={"mode": mode, "photos": len(unique)},
    )
    return sample


def _test(sample: Sample, test_id: int) -> SampleTest:
    try:
        return sample.tests.select_for_update().get(pk=test_id)
    except SampleTest.DoesNotExist:
        raise field_error("test", "not_found", "Unknown test.") from None


@transaction.atomic
def assign(
    actor: User,
    sample: Sample,
    test_id: int,
    assignee: User,
    *,
    request: HttpLike = None,
) -> SampleTest:
    _require(actor, APPROVE)
    sample = _lock(sample, State.IN_LAB, State.TESTING)
    test = _test(sample, test_id)
    if test.done:
        raise WrongState()
    if not assignee.is_active or MANAGE not in codes_for(assignee):
        raise field_error(
            "assignee", "sample_not_tester", "This person cannot run sample tests."
        )
    if test.assignee_id and test.assignee_id != assignee.pk:
        lab.close_tasks_for(sample, f"test:{test.pk}")
    test.assignee = assignee
    test.save(update_fields=["assignee"])
    if sample.state == State.IN_LAB:
        sample.state = State.TESTING
        sample.save(update_fields=["state"])
    lab.open_task(
        TEST_TASK,
        f"اختبار {rules.label_of(test.key)} — {sample.code}"[:500],
        assignee=assignee,
        link=sample,
        stage=f"test:{test.pk}",
        from_user=actor,
    )
    audit.record(
        "samples.test.assigned",
        actor=actor,
        request=request,
        target=sample,
        meta={"test": test.key, "assignee": assignee.pk},
    )
    return test


def _advance(sample: Sample) -> None:
    """Every test done → «بانتظار التشييك»."""
    if (
        sample.state in (State.IN_LAB, State.TESTING)
        and not sample.tests.filter(done=False).exists()
    ):
        sample.state = State.CHECKING
        sample.save(update_fields=["state"])


@transaction.atomic
def upload_result(
    actor: User,
    sample: Sample,
    test_id: int,
    stored: StoredFile,
    *,
    request: HttpLike = None,
) -> SampleTest:
    """One result file per test; the test is then done (only after receipt)."""
    sample = _lock(sample, State.IN_LAB, State.TESTING, State.CHECKING)
    test = _test(sample, test_id)
    if stored.kind not in RESULT_KINDS or stored.created_by_id != actor.pk:
        raise field_error("file", "file_not_usable", "Upload the result file first.")
    test.result_file = stored
    test.done = True
    test.done_by = actor
    test.done_at = timezone.now()
    test.save(update_fields=["result_file", "done", "done_by", "done_at"])
    lab.close_tasks_for(sample, f"test:{test.pk}")
    if sample.state == State.IN_LAB:
        sample.state = State.TESTING
        sample.save(update_fields=["state"])
    _advance(sample)
    audit.record(
        "samples.test.done",
        actor=actor,
        request=request,
        target=sample,
        meta={"test": test.key, "file": str(stored.pk)},
    )
    return test


@transaction.atomic
def request_extra(
    actor: User,
    sample: Sample,
    key: str,
    reason: str,
    *,
    request: HttpLike = None,
) -> ExtraTestRequest:
    """An extra test, with a reason, for the engineer to approve."""
    sample = _lock(sample, State.IN_LAB, State.TESTING, State.CHECKING)
    reason = reason.strip()
    if key not in rules.allowed_tests(sample.sample_type):
        raise field_error("key", "invalid_choice", "Unknown test.")
    if (
        sample.tests.filter(key=key).exists()
        or sample.extra_requests.filter(key=key, state=ExtraState.PENDING).exists()
    ):
        raise field_error("key", "sample_test_exists", "The sample has this test.")
    if not reason:
        raise field_error("reason", "required", "Give the reason.")
    extra = ExtraTestRequest.objects.create(
        sample=sample, key=key, reason=reason[:300], requested_by=actor
    )
    lab.open_task(
        EXTRA_TASK,
        f"طلب اختبار إضافي {rules.label_of(key)} — {sample.code}"[:500],
        audience=APPROVE,
        link=sample,
        stage=f"extra:{extra.pk}",
        from_user=actor,
    )
    audit.record(
        "samples.extra.requested",
        actor=actor,
        request=request,
        target=sample,
        meta={"test": key, "reason": extra.reason},
    )
    return extra


@transaction.atomic
def decide_extra(
    actor: User,
    sample: Sample,
    extra_id: int,
    approve: bool,
    *,
    request: HttpLike = None,
) -> ExtraTestRequest:
    _require(actor, APPROVE)
    sample = _lock(sample, State.IN_LAB, State.TESTING, State.CHECKING)
    try:
        extra = sample.extra_requests.select_for_update().get(
            pk=extra_id, state=ExtraState.PENDING
        )
    except ExtraTestRequest.DoesNotExist:
        raise WrongState() from None
    extra.state = ExtraState.APPROVED if approve else ExtraState.REJECTED
    extra.decided_by = actor
    extra.decided_at = timezone.now()
    extra.save(update_fields=["state", "decided_by", "decided_at"])
    if approve:
        SampleTest.objects.create(
            sample=sample, key=extra.key, added=True, reason=extra.reason
        )
        if sample.state == State.CHECKING:
            sample.state = State.TESTING
            sample.save(update_fields=["state"])
    lab.close_tasks_for(sample, f"extra:{extra.pk}")
    audit.record(
        "samples.extra.decided",
        actor=actor,
        request=request,
        target=sample,
        meta={"test": extra.key, "approved": approve},
    )
    return extra


@transaction.atomic
def issue(actor: User, sample: Sample, *, request: HttpLike = None) -> Sample:
    """«صدر»: by the engineer, once every test has its result."""
    _require(actor, APPROVE)
    sample = _lock(sample, State.CHECKING)
    if sample.extra_requests.filter(state=ExtraState.PENDING).exists():
        raise WrongState()
    sample.state = State.ISSUED
    sample.issued_by = actor
    sample.issued_at = timezone.now()
    sample.save(update_fields=["state", "issued_by", "issued_at"])
    audit.record(
        "samples.sample.issued",
        actor=actor,
        request=request,
        target=sample,
        after=_snapshot(sample),
    )
    return sample


def dispose_on(sample: Sample) -> str:
    if sample.received_on is None:
        return "الاستلام + 15 يوم"
    return rules.dispose_on(sample.received_on).isoformat()
