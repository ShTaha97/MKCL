"""Bulk final approval and bulk restamp as background jobs (D-010, D-111, D-116).

`start` records a `BulkJob` and queues it through `apps.core.jobs.enqueue`, the one
place this app reaches the job layer. `run` does the work, one report at a time,
each in its own transaction, through the same services as a single action. It
records every result as it goes, so a run that is cut off and started again skips
the reports already done. Progress is kept simple: done and failed counts.
"""

from collections.abc import Sequence

from django.db import transaction
from django.http import HttpRequest
from django.utils import timezone
from rest_framework.exceptions import APIException
from rest_framework.request import Request

from apps.accounts.models import User
from apps.core import audit, jobs
from apps.notifications.services import notify

from . import policy, services, stamping
from .models import BulkAction, BulkJob, BulkState, ReportStatus
from .tasks import run_bulk_job

MAX_REPORTS = 10_000
OK = "ok"


def restamp_candidates(user: User) -> list[int]:
    """Approved reports whose stamp is older than the current design."""
    reports = policy.visible_reports(user).filter(
        status=ReportStatus.FINISHED,
        confirmed=True,
        served_version__isnull=False,
        stamp_version__lt=stamping.STAMP_VERSION,
    )
    return list(reports.order_by("pk").values_list("pk", flat=True)[:MAX_REPORTS])


@transaction.atomic
def start(
    actor: User,
    action: str,
    report_ids: Sequence[int],
    *,
    request: HttpRequest | Request | None = None,
) -> BulkJob:
    """The caller has checked the permission for `action`."""
    ids = list(dict.fromkeys(report_ids))[:MAX_REPORTS]
    job = BulkJob.objects.create(action=action, report_ids=ids, created_by=actor)
    audit.record(
        "barcode.bulk.started",
        actor=actor,
        request=request,
        target=job,
        meta={"action": action, "reports": len(ids)},
    )
    jobs.enqueue(run_bulk_job, job.pk)
    return job


def run(job_id: int) -> None:
    """Runs a job to its end. Safe to call again for the same job."""
    with transaction.atomic():
        job = BulkJob.objects.select_for_update().filter(pk=job_id).first()
        if job is None or job.state == BulkState.DONE:
            return
        job.state = BulkState.RUNNING
        job.started_at = job.started_at or timezone.now()
        job.save(update_fields=["state", "started_at"])

    actor = job.created_by
    action = (
        services.final_approve if job.action == BulkAction.APPROVE else services.restamp
    )
    for report_id in job.report_ids:
        key = str(report_id)
        if key in job.results:
            continue
        report = policy.visible_reports(actor).filter(pk=report_id).first()
        if report is None:
            outcome = "not_found"
        else:
            try:
                action(actor, report)
                outcome = OK
            except APIException as error:
                outcome = str(getattr(error.detail, "code", "") or error.default_code)
        job.results[key] = outcome
        job.save(update_fields=["results"])

    job.state = BulkState.DONE
    job.finished_at = timezone.now()
    job.save(update_fields=["state", "finished_at"])
    notify(
        [actor],
        "barcode.bulk.finished",
        params={
            "action": job.action,
            "done": job.done_count,
            "failed": job.failed_count,
        },
        target=job,
    )
