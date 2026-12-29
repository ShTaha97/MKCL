"""Writing the audit log (D-052, D-054, architecture §5).

Services call `record` inside the transaction of the change, so that a refused or
failed change leaves no event. Never pass a password or a secret value.
"""

import ipaddress
from typing import Any

from django.contrib.auth.models import AnonymousUser
from django.db import models
from django.http import HttpRequest
from rest_framework.request import Request

from apps.accounts.models import User

from .models import AuditEvent

# A new kind of event is added here first: a mistyped code must fail loudly.
ACTIONS: frozenset[str] = frozenset(
    {
        "auth.login.succeeded",
        "auth.login.failed",
        "auth.login.throttled",
        "auth.logout",
        "auth.password.changed",
        "auth.password.change_failed",
        "auth.password.temporary_set",
        "accounts.superuser.created",
        "accounts.user.created",
        "accounts.user.updated",
        "accounts.user.suspended",
        "accounts.user.reactivated",
        "access.role.created",
        "access.role.updated",
        "access.role.deleted",
        "access.user_roles.changed",
        "secrets.set",
        "secrets.deleted",
        "master.customer.created",
        "master.customer.updated",
        "master.customer.archived",
        "master.customer.restored",
        "master.customer.deleted",
        "master.customer.id_viewed",
        "master.customer.id_searched",
        "master.office.created",
        "master.office.updated",
        "master.office.archived",
        "master.office.restored",
        "master.office.deleted",
        "master.plot.created",
        "master.plot.updated",
        "master.plot.archived",
        "master.plot.restored",
        "master.plot.deleted",
        "master.project.created",
        "master.project.updated",
        "master.project.archived",
        "master.project.restored",
        "master.project.deleted",
        "master.plot.approved",
        "master.plot.owner_changed",
        "barcode.type.created",
        "barcode.type.updated",
        "barcode.type.deleted",
        "barcode.report.created",
        "barcode.report.updated",
        "barcode.report.people_changed",
        "barcode.report.uploaded",
        "barcode.report.sent",
        "barcode.report.rejected",
        "barcode.report.approved",
        "barcode.report.restamped",
        "barcode.report.deleted",
        "barcode.report.version_deleted",
        "barcode.report.note_added",
        "barcode.bulk.started",
        "settlement.set.created",
        "settlement.set.updated",
        "settlement.set.deleted",
        "settlement.footing.created",
        "settlement.footing.updated",
        "settlement.footing.deleted",
        "settlement.file.uploaded",
        "settlement.file.removed",
        "verify.photo.created",
        "verify.photo.updated",
        "verify.photo.deleted",
        "verify.photo.reordered",
        "legacy.import.finished",
        "legacy.audit_line",
        # Lab common machinery (Phase 5).
        "lab.task.created",
        "lab.task.done",
        "lab.alert.resolved",
        "lab.inbox.created",
        "lab.inbox.updated",
        "lab.inbox.extracted",
        "lab.inbox.handled",
        "lab.inbox.dismissed",
        "lab.inbox.reopened",
        "lab.settings.updated",
        "lab.template.created",
        "lab.template.deleted",
        "soil.project.created",
        "soil.project.updated",
        "soil.stage.changed",
        "soil.location.set",
        "soil.deed.attached",
        "soil.deed.read",
        "soil.deed.confirmed",
        "soil.plot.linked",
        "soil.plot.returned",
        "soil.rig.created",
        "soil.rig.updated",
        "soil.dispatch.changed",
        "soil.dispatch.approved",
        "soil.field.arrived",
        "soil.field.problem",
        "soil.field.photo",
        "soil.field.saved",
        "soil.field.submitted",
        "soil.hold.resolved",
        "soil.description.saved",
        "soil.description.copied",
        "soil.samples.requested",
        "soil.samples.arrived",
        "soil.log.approved",
        "soil.recommendations.edited",
        "soil.report.assigned",
        "soil.report.uploaded",
        "soil.report.reviewed",
        "soil.report.returned",
        "soil.report.working_file",
        "soil.report.issued",
        "soil.report.final_rejected",
        "soil.report.corrected",
        # Level receipts (Phase 8).
        "receipts.receipt.created",
        "receipts.receipt.updated",
        "receipts.summary.confirmed",
        "receipts.receipt.assigned",
        "receipts.receipt.scheduled",
        "receipts.visit.photo",
        "receipts.visit.submitted",
        "receipts.receipt.base_switched",
        "receipts.receipt.decided",
        "receipts.receipt.approved",
        "receipts.receipt.returned",
        "receipts.receipt.payment",
        "receipts.note.added",
        "receipts.past.created",
        "receipts.past.updated",
        "receipts.past.deleted",
        # Lab samples (Phase 9).
        "samples.sample.created",
        "samples.sample.received",
        "samples.test.assigned",
        "samples.test.done",
        "samples.extra.requested",
        "samples.extra.decided",
        "samples.sample.issued",
        # Compaction (Phase 10).
        "compaction.contract.created",
        "compaction.contract.receipt_linked",
        "compaction.request.created",
        "compaction.request.paid",
        "compaction.request.assigned",
        "compaction.entry.saved",
        "compaction.request.sent",
        "compaction.request.checked",
        "compaction.request.returned",
        "compaction.request.approved",
        # Concrete pours (Phase 11).
        "concrete.pour.created",
        "concrete.pour.distributed",
        "concrete.pour.executed",
        "concrete.receiver.assigned",
        "concrete.pour.delivered",
        "concrete.pour.coded",
        "concrete.nc.recorded",
        "concrete.nc.fixed",
        "concrete.pour.stored",
        "concrete.age.opened_early",
        "concrete.age.extracted",
        "concrete.results.saved",
        "concrete.report.sent",
        "concrete.report.reviewed",
        "concrete.report.returned",
        "concrete.report.approved",
        "access.roles.topped_up",
        "trial.deleted",
        "ai.call",
        "ai.settings.updated",
        "ai.connection.tested",
    }
)


def record(
    action: str,
    *,
    actor: User | AnonymousUser | None = None,
    request: HttpRequest | Request | None = None,
    target: models.Model | None = None,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
    meta: dict[str, Any] | None = None,
) -> AuditEvent:
    """Appends one event.

    Without `actor`, the request's signed-in user is the actor. Pass
    `AnonymousUser()` when nobody is, whatever session the request carries.
    """
    if action not in ACTIONS:
        raise ValueError(f"Unknown audit action: {action}")
    if actor is None and request is not None:
        actor = getattr(request, "user", None)
    user = actor if isinstance(actor, User) else None
    return AuditEvent.objects.create(
        action=action,
        actor_id=user.pk if user else None,
        actor_label=user.username if user else "",
        target_type=target._meta.label_lower if target is not None else "",
        target_id=str(target.pk) if target is not None else "",
        before=before,
        after=after,
        ip=_client_ip(request),
        meta=meta or {},
    )


def _client_ip(request: HttpRequest | Request | None) -> str | None:
    if request is None:
        return None
    try:
        return str(ipaddress.ip_address(request.META.get("REMOTE_ADDR", "")))
    except ValueError:  # absent, or a Unix socket
        return None
