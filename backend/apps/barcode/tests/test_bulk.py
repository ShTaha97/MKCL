"""P3-T05: bulk final approval and bulk restamp as jobs (D-010, D-111, D-116).

`bulk.start` records the job and queues it through `apps.core.jobs.enqueue`; tests
run it inline. Progress is simple: state, total, done, failed and the error codes.
"""

from typing import Any

import pytest
from django.test import override_settings

from apps.accounts.models import User
from apps.barcode import bulk, services
from apps.barcode.models import BulkJob, BulkState, Report, ReportStatus, ReportType
from apps.core.models import AuditEvent, QueuedJob
from apps.master.models import Project
from apps.notifications.models import Notification

from .conftest import fresh, make_report, pdf_upload
from .pdfs import encrypted_pdf

pytestmark = pytest.mark.django_db
S = ReportStatus


def awaiting(
    number: str,
    engineer: User,
    manager: User,
    report_type: ReportType,
    project: Project,
    data: bytes | None = None,
) -> Report:
    report = make_report(
        engineer,
        report_type,
        project,
        number=number,
        responsible=engineer,
        approver=manager,
    )
    services.upload_file(engineer, report, pdf_upload(engineer, data))
    return services.send(manager, report)


def test_bulk_approve_runs_each_report_and_records_failures(
    django_capture_on_commit_callbacks: Any,
    engineer: User,
    manager: User,
    final: User,
    report_type: ReportType,
    project: Project,
) -> None:
    good = awaiting("B-1", engineer, manager, report_type, project)
    locked = awaiting("B-2", engineer, manager, report_type, project, encrypted_pdf())
    not_ready = make_report(engineer, report_type, project, number="B-3")

    with django_capture_on_commit_callbacks(execute=True):
        job = bulk.start(final, "approve", [good.pk, locked.pk, not_ready.pk, 999999])

    job = BulkJob.objects.get(pk=job.pk)
    assert job.state == BulkState.DONE
    assert job.done_count == 1
    assert job.failed_count == 3
    assert job.results == {
        str(good.pk): "ok",
        str(locked.pk): "pdf_encrypted",
        str(not_ready.pk): "final_denied",
        "999999": "not_found",
    }
    assert fresh(good).status == S.FINISHED
    assert fresh(locked).status == S.AWAITING_FINAL
    assert AuditEvent.objects.filter(action="barcode.bulk.started").count() == 1
    finished = Notification.objects.get(recipient=final, kind="barcode.bulk.finished")
    assert finished.params == {"action": "approve", "done": 1, "failed": 3}


def test_a_rerun_skips_what_is_done(
    engineer: User,
    manager: User,
    final: User,
    report_type: ReportType,
    project: Project,
) -> None:
    first = awaiting("R-1", engineer, manager, report_type, project)
    second = awaiting("R-2", engineer, manager, report_type, project)
    job = BulkJob.objects.create(
        action="approve",
        report_ids=[first.pk, second.pk],
        results={str(first.pk): "ok"},
        created_by=final,
        state=BulkState.RUNNING,
    )
    bulk.run(job.pk)
    job.refresh_from_db()
    assert job.results == {str(first.pk): "ok", str(second.pk): "ok"}
    # first was never touched by this run.
    assert fresh(first).status == S.AWAITING_FINAL
    assert fresh(second).status == S.FINISHED
    bulk.run(job.pk)  # a finished job is left alone
    bulk.run(424242)  # a missing job too


def test_bulk_restamp_of_out_of_date_stamps(
    engineer: User,
    manager: User,
    final: User,
    report_type: ReportType,
    project: Project,
) -> None:
    report = awaiting("S-1", engineer, manager, report_type, project)
    services.final_approve(final, report)
    current = awaiting("S-2", engineer, manager, report_type, project)
    services.final_approve(final, current)
    Report.objects.filter(pk=report.pk).update(stamp_version=1)

    assert bulk.restamp_candidates(final) == [report.pk]
    job = bulk.start(final, "restamp", bulk.restamp_candidates(final))
    bulk.run(job.pk)
    assert BulkJob.objects.get(pk=job.pk).results == {str(report.pk): "ok"}
    assert bulk.restamp_candidates(final) == []


@override_settings(MKCL_JOBS_BACKEND="cron")
def test_under_cron_the_job_is_queued_as_a_row(
    engineer: User, final: User, report_type: ReportType, project: Project
) -> None:
    report = make_report(engineer, report_type, project)
    bulk.start(final, "approve", [report.pk, report.pk])
    queued = QueuedJob.objects.get()
    assert queued.task == "apps.barcode.tasks.run_bulk_job"
    job = BulkJob.objects.get()
    assert job.report_ids == [report.pk]
    assert job.state == BulkState.PENDING
