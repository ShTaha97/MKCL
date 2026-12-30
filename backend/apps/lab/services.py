"""Tasks, alerts, the intake inbox and the lab settings (P5-T01, T02, T05).

Later phases use the task and alert API:
- `open_task(kind, text, assignee=... | audience=..., link=record, stage=...)`
- `close_tasks_for(record, stage)` when that work is done (D-123);
- `raise_alert(department, level, text, key=...)` and `resolve_alerts(key)`;
- `register_today_card(provider)` for cards on «لوحة اليوم» (P8's morning card).
"""

import datetime
from collections.abc import Callable, Iterable, Mapping
from typing import Any

from django.contrib.contenttypes.models import ContentType
from django.db import models, transaction
from django.db.models import Q, QuerySet
from django.http import HttpRequest
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from rest_framework import status
from rest_framework.exceptions import APIException, ErrorDetail, ValidationError
from rest_framework.request import Request

from apps.access.catalogue import CODES
from apps.access.checks import codes_for
from apps.accounts.models import User
from apps.ai import service as ai
from apps.core import audit, idempotency
from apps.core.models import FileKind, StoredFile
from apps.master import services as master
from apps.master.models import Customer

from . import labsettings
from .departments import DEPARTMENTS, departments_for
from .models import (
    Alert,
    AlertLevel,
    InboxItem,
    InboxStatus,
    LabSetting,
    LabTemplate,
    Task,
)

HttpLike = HttpRequest | Request | None
MANAGER_CODE = "lab.alerts.view_all"
# An alert older than this shows red (spec §5.3), computed when read.
RED_AFTER = datetime.timedelta(hours=24)

# Task kinds (D-123). Later phases add theirs with `register_task_kinds`; the
# text stays as the old wording.
TASK_KINDS: set[str] = {"manual", "lab.final_approval"}


def register_task_kinds(*kinds: str) -> None:
    """Lets a module open tasks of these kinds (from its AppConfig.ready())."""
    TASK_KINDS.update(kinds)


class NotYours(APIException):
    status_code = status.HTTP_403_FORBIDDEN
    default_code = "task_not_yours"
    default_detail = _("This task is not yours to finish.")


class AlreadyClosed(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "already_closed"
    default_detail = _("This has already been closed.")


class InboxNotOpen(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "inbox_not_open"
    default_detail = _("This message has already been handled or dismissed.")


def _field_error(name: str, code: str, message: Any) -> ValidationError:
    return ValidationError({name: [ErrorDetail(str(message), code=code)]})


def _link(record: models.Model | None) -> tuple[ContentType | None, str]:
    if record is None:
        return None, ""
    return ContentType.objects.get_for_model(record), str(record.pk)


def is_manager(user: User) -> bool:
    return MANAGER_CODE in codes_for(user)


# Tasks ------------------------------------------------------------------------


def open_task(
    kind: str,
    text: str,
    *,
    assignee: User | None = None,
    audience: str = "",
    link: models.Model | None = None,
    stage: str = "",
    due: datetime.date | None = None,
    from_user: User | None = None,
) -> Task:
    """Opens a task, or returns the same open one (same kind, owner, link, stage)."""
    if kind not in TASK_KINDS:
        raise ValueError(f"Unknown task kind: {kind}")
    if (assignee is None) == (not audience):
        raise ValueError("A task needs exactly one of assignee or audience")
    if audience and audience not in CODES:
        raise ValueError(f"Unknown permission code: {audience}")
    link_type, link_id = _link(link)
    if link is not None:
        existing = Task.objects.filter(
            kind=kind,
            assignee=assignee,
            audience=audience,
            link_type=link_type,
            link_id=link_id,
            stage=stage,
            done_at__isnull=True,
        ).first()
        if existing is not None:
            return existing
    task = Task.objects.create(
        kind=kind,
        text=text,
        assignee=assignee,
        audience=audience,
        link_type=link_type,
        link_id=link_id,
        stage=stage,
        due=due,
        from_user=from_user,
    )
    audit.record(
        "lab.task.created",
        actor=from_user,
        target=task,
        after={
            "kind": kind,
            "assignee": assignee.pk if assignee else None,
            "audience": audience,
            "stage": stage,
        },
    )
    return task


def close_tasks_for(record: models.Model, stage: str | None = None) -> int:
    """Closes the open tasks linked to `record` (and `stage`, if given)."""
    link_type, link_id = _link(record)
    tasks = Task.objects.filter(
        link_type=link_type, link_id=link_id, done_at__isnull=True
    )
    if stage is not None:
        tasks = tasks.filter(stage=stage)
    return tasks.update(done_at=timezone.now(), closed_automatically=True)


def _owned_by(user: User) -> Q:
    codes = codes_for(user)
    return Q(assignee=user) | Q(assignee__isnull=True, audience__in=codes)


def my_tasks(user: User) -> QuerySet[Task]:
    return Task.objects.filter(_owned_by(user), done_at__isnull=True)


def team_tasks(user: User) -> QuerySet[Task]:
    """Every open task that is not the user's own; managers only."""
    if not is_manager(user):
        return Task.objects.none()
    return Task.objects.filter(done_at__isnull=True).exclude(_owned_by(user))


def visible_tasks(user: User) -> QuerySet[Task]:
    if is_manager(user):
        return Task.objects.all()
    return Task.objects.filter(_owned_by(user))


@transaction.atomic
def assign_task(
    actor: User,
    *,
    assignee: User,
    text: str,
    due: datetime.date | None = None,
    request: HttpLike = None,
) -> Task:
    """A manager's «توجيه مهمة». The view checks `lab.tasks.assign`."""
    if not assignee.is_active or "lab.access" not in codes_for(assignee):
        raise _field_error(
            "assignee", "not_lab_member", _("Choose an active member of the lab.")
        )
    task = open_task(
        "manual", text.strip(), assignee=assignee, due=due, from_user=actor
    )
    return task


@transaction.atomic
def finish_task(actor: User, task: Task, *, request: HttpLike = None) -> Task:
    task = Task.objects.select_for_update().get(pk=task.pk)
    if task.done_at is not None:
        raise AlreadyClosed()
    if not (
        Task.objects.filter(_owned_by(actor), pk=task.pk).exists() or is_manager(actor)
    ):
        raise NotYours()
    task.done_at = timezone.now()
    task.done_by = actor
    task.save(update_fields=["done_at", "done_by"])
    audit.record("lab.task.done", actor=actor, request=request, target=task)
    return task


def lab_members() -> QuerySet[User]:
    """Active people who may use the lab, for the assign picker."""
    users = User.objects.filter(is_active=True)
    holders = users.filter(
        Q(is_superuser=True)
        | Q(
            roles__permissions__code="lab.access",
            roles__permissions__is_active=True,
        )
    )
    return holders.distinct().order_by("display_name", "username")


# Alerts -----------------------------------------------------------------------


def raise_alert(
    department: str,
    level: str,
    text: str,
    *,
    key: str = "",
    link: str = "",
    record: models.Model | None = None,
    recipients: Iterable[User] = (),
) -> Alert:
    """Opens an alert. With a key, an open alert with that key is updated instead
    and keeps its `since`, so its age (and the red mark) carries on."""
    if department not in DEPARTMENTS:
        raise ValueError(f"Unknown department: {department}")
    if level not in AlertLevel.values:
        raise ValueError(f"Unknown alert level: {level}")
    link_type, link_id = _link(record)
    values = {
        "department": department,
        "level": level,
        "text": text,
        "link": link,
        "link_type": link_type,
        "link_id": link_id,
    }
    with transaction.atomic():
        alert = None
        if key:
            alert = (
                Alert.objects.select_for_update()
                .filter(key=key, resolved_at__isnull=True)
                .first()
            )
        if alert is None:
            alert = Alert.objects.create(key=key, **values)
        else:
            for name, item in values.items():
                setattr(alert, name, item)
            alert.save()
        people = list(recipients)
        if people:
            alert.recipients.add(*people)
    return alert


def resolve_alerts(key: str) -> int:
    """Closes the open alert with this key, when its cause has gone."""
    return Alert.objects.filter(key=key, resolved_at__isnull=True).update(
        resolved_at=timezone.now()
    )


@transaction.atomic
def resolve_alert(actor: User, alert: Alert, *, request: HttpLike = None) -> Alert:
    alert = Alert.objects.select_for_update().get(pk=alert.pk)
    if alert.resolved_at is not None:
        raise AlreadyClosed()
    alert.resolved_at = timezone.now()
    alert.resolved_by = actor
    alert.save(update_fields=["resolved_at", "resolved_by"])
    audit.record("lab.alert.resolved", actor=actor, request=request, target=alert)
    return alert


def visible_alerts(user: User) -> QuerySet[Alert]:
    """Open alerts. Managers see all; others their departments or their own."""
    alerts = Alert.objects.filter(resolved_at__isnull=True)
    if is_manager(user):
        return alerts
    mine = departments_for(codes_for(user))
    return alerts.filter(Q(department__in=mine) | Q(recipients=user)).distinct()


def is_red(alert: Alert, now: datetime.datetime | None = None) -> bool:
    moment = now or timezone.now()
    return alert.level == AlertLevel.BAD or moment - alert.since >= RED_AFTER


def unlink_trial(content_type: ContentType, ids: list[str]) -> int:
    """Deletes the tasks and alerts of trial records about to be deleted."""
    tasks, _t = Task.objects.filter(link_type=content_type, link_id__in=ids).delete()
    alerts, _a = Alert.objects.filter(link_type=content_type, link_id__in=ids).delete()
    return tasks + alerts


# «لوحة اليوم» cards -----------------------------------------------------------

# A provider returns its cards for the user: [{"kind": str, ...}]. P8 adds the
# level-receipt morning card here. With none registered the board shows none.
_TODAY_CARDS: list[Callable[[User], list[dict[str, Any]]]] = []


def register_today_card(provider: Callable[[User], list[dict[str, Any]]]) -> None:
    if provider not in _TODAY_CARDS:
        _TODAY_CARDS.append(provider)


def today_cards(user: User) -> list[dict[str, Any]]:
    return [card for provider in _TODAY_CARDS for card in provider(user)]


# Intake inbox -----------------------------------------------------------------

SUGGESTION_FIELDS = ai.INTAKE_FIELDS


def _snapshot(item: InboxItem) -> dict[str, Any]:
    return {
        "status": item.status,
        "sender_name": item.sender_name,
        "sender_phone": item.sender_phone,
        "suggestion": item.suggestion,
    }


def create_inbox_item(
    actor: User,
    data: Mapping[str, Any],
    *,
    client_uuid: Any = None,
    request: HttpLike = None,
) -> tuple[InboxItem, bool]:
    """Stores a pasted message. Sending the same `client_uuid` again is harmless."""

    def create() -> InboxItem:
        item = InboxItem.objects.create(
            text=data["text"].strip(),
            sender_name=data.get("sender_name", "").strip(),
            sender_phone=data.get("sender_phone", "").strip(),
            is_trial=bool(data.get("is_trial", False)),
            client_uuid=client_uuid,
            created_by=actor,
        )
        audit.record(
            "lab.inbox.created",
            actor=actor,
            request=request,
            target=item,
            after={**_snapshot(item), "is_trial": item.is_trial},
        )
        return item

    return idempotency.create_once(InboxItem, client_uuid, create)


def _locked_open(item: InboxItem) -> InboxItem:
    locked = InboxItem.objects.select_for_update().get(pk=item.pk)
    if locked.status != InboxStatus.NEW:
        raise InboxNotOpen()
    return locked


@transaction.atomic
def update_inbox_item(
    actor: User, item: InboxItem, data: Mapping[str, Any], *, request: HttpLike = None
) -> InboxItem:
    """A person edits the sender or confirms/corrects the suggested request."""
    item = _locked_open(item)
    before = _snapshot(item)
    for name in ("sender_name", "sender_phone"):
        if name in data:
            setattr(item, name, data[name].strip())
    if "suggestion" in data:
        item.suggestion = {
            name: str(data["suggestion"].get(name, "")).strip()
            for name in SUGGESTION_FIELDS
        }
    item.save()
    audit.record(
        "lab.inbox.updated",
        actor=actor,
        request=request,
        target=item,
        before=before,
        after=_snapshot(item),
    )
    return item


def extract_with_ai(
    actor: User, item: InboxItem, *, request: HttpLike = None
) -> InboxItem:
    """Claude suggests the request (D-011). Nothing is created from it yet.

    The call runs outside any transaction, so a slow answer holds no lock.
    """
    if item.status != InboxStatus.NEW:
        raise InboxNotOpen()
    suggestion = ai.extract_request(item.text, actor, request=request)
    with transaction.atomic():
        item = _locked_open(item)
        item.suggestion = suggestion
        item.suggested_by_ai = True
        item.save(update_fields=["suggestion", "suggested_by_ai"])
        # Only which fields were filled: the content stays out of the log.
        filled = sorted(name for name, value in suggestion.items() if value)
        audit.record(
            "lab.inbox.extracted",
            actor=actor,
            request=request,
            target=item,
            meta={"filled": filled},
        )
    return item


@transaction.atomic
def create_customer_from(
    actor: User, item: InboxItem, data: Mapping[str, Any], *, request: HttpLike = None
) -> Customer:
    """Creates the customer through the master service and marks the item handled.

    A soil request is made by `apps.soil` (soil/inbox/<id>/convert/).
    """
    item = _locked_open(item)
    customer = master.create_customer(actor, data, request=request)
    _close(actor, item, InboxStatus.HANDLED, request, customer=customer)
    return customer


def _close(
    actor: User,
    item: InboxItem,
    new_status: str,
    request: HttpLike,
    *,
    customer: Customer | None = None,
) -> None:
    before = _snapshot(item)
    item.status = new_status
    item.handled_at = timezone.now()
    item.handled_by = actor
    if customer is not None:
        item.customer = customer
    item.save()
    action = (
        "lab.inbox.handled"
        if new_status == InboxStatus.HANDLED
        else "lab.inbox.dismissed"
    )
    audit.record(
        action,
        actor=actor,
        request=request,
        target=item,
        before=before,
        after=_snapshot(item),
        meta={"customer": customer.pk} if customer else None,
    )


@transaction.atomic
def mark_handled(actor: User, item: InboxItem, *, request: HttpLike = None) -> None:
    _close(actor, _locked_open(item), InboxStatus.HANDLED, request)


def lock_open_item(item: InboxItem) -> InboxItem:
    """The item, locked, if it is still new (`inbox_not_open` otherwise).

    For modules that turn a message into their own record (P6 soil requests);
    call inside the transaction that creates it, then `close_converted`.
    """
    return _locked_open(item)


def close_converted(
    actor: User,
    item: InboxItem,
    *,
    customer: Customer | None = None,
    request: HttpLike = None,
) -> None:
    """Marks a locked item handled once a module has made its record from it."""
    _close(actor, item, InboxStatus.HANDLED, request, customer=customer)


@transaction.atomic
def dismiss(actor: User, item: InboxItem, *, request: HttpLike = None) -> None:
    _close(actor, _locked_open(item), InboxStatus.DISMISSED, request)


@transaction.atomic
def reopen(actor: User, item: InboxItem, *, request: HttpLike = None) -> None:
    item = InboxItem.objects.select_for_update().get(pk=item.pk)
    if item.status != InboxStatus.DISMISSED:
        raise _field_error(
            "status", "not_dismissed", _("Only a dismissed message can be reopened.")
        )
    item.status = InboxStatus.NEW
    item.handled_at = None
    item.handled_by = None
    item.save()
    audit.record("lab.inbox.reopened", actor=actor, request=request, target=item)


# Lab settings and templates ---------------------------------------------------


@transaction.atomic
def update_settings(
    actor: User, values: Mapping[str, Any], *, request: HttpLike = None
) -> dict[str, Any]:
    cleaned = labsettings.clean(values)
    before = labsettings.all_values()
    for key, item in cleaned.items():
        LabSetting.objects.update_or_create(
            key=key, defaults={"value": item, "updated_by": actor}
        )
    after = labsettings.all_values()
    changed = {key for key in cleaned if before[key] != after[key]}
    if changed:
        audit.record(
            "lab.settings.updated",
            actor=actor,
            request=request,
            before={key: before[key] for key in sorted(changed)},
            after={key: after[key] for key in sorted(changed)},
        )
    return after


TEMPLATE_KINDS = (FileKind.SHEET, FileKind.PDF)
TEMPLATE_MAX_BYTES = 20 * 1024 * 1024


@transaction.atomic
def add_template(
    actor: User,
    *,
    name: str,
    notes: str,
    file: StoredFile,
    request: HttpLike = None,
) -> LabTemplate:
    """A finished upload of the actor's, Excel or PDF, up to 20 MB (spec §6.7)."""
    used = LabTemplate.objects.filter(file=file).exists()
    if (
        file.kind not in TEMPLATE_KINDS
        or file.created_by_id != actor.pk
        or file.size > TEMPLATE_MAX_BYTES
        or used
    ):
        raise _field_error(
            "file",
            "file_not_usable",
            _("Upload an Excel or PDF file of up to 20 MB first."),
        )
    template = LabTemplate.objects.create(
        name=name.strip(), notes=notes.strip(), file=file, created_by=actor
    )
    audit.record(
        "lab.template.created",
        actor=actor,
        request=request,
        target=template,
        after={"name": template.name, "file": str(file.pk)},
    )
    return template


@transaction.atomic
def delete_template(
    actor: User, template: LabTemplate, *, request: HttpLike = None
) -> None:
    # The stored file is kept (files are never changed or lost); only the entry goes.
    audit.record(
        "lab.template.deleted",
        actor=actor,
        request=request,
        target=template,
        before={"name": template.name, "file": str(template.file_id)},
    )
    template.delete()
