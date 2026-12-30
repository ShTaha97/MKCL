"""H-01: the job layer (D-111), mostly in cron mode."""

import datetime
from collections.abc import Iterator
from io import StringIO
from typing import Any

import pytest
from celery import shared_task
from celery.schedules import crontab
from django.core.exceptions import ImproperlyConfigured
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import DEFAULT_DB_ALIAS, connections, transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.core import jobs
from apps.core.models import JobStatus, PeriodicJobRun, QueuedJob, UploadSession

pytestmark = pytest.mark.django_db

CALLS: list[tuple[Any, ...]] = []


@shared_task
def note(*args: Any, **kwargs: Any) -> None:
    CALLS.append((*args, *kwargs.values()))


@shared_task
def explode() -> None:
    raise RuntimeError("boom")


@pytest.fixture(autouse=True)
def cron(settings: Any) -> Iterator[None]:
    settings.MKCL_JOBS_BACKEND = "cron"
    settings.CELERY_BEAT_SCHEDULE = {}
    CALLS.clear()
    yield


def every(seconds: float, task: str = note.name) -> dict[str, Any]:
    return {"tick": {"task": task, "schedule": seconds, "args": ("tick",)}}


def test_a_queued_job_waits_for_the_runner_and_runs_once() -> None:
    jobs.enqueue(note, 1, extra="two")
    assert CALLS == []

    assert jobs.run_pending() == {"done": 1, "failed": 0}
    assert jobs.run_pending() == {"done": 0, "failed": 0}

    assert CALLS == [(1, "two")]
    job = QueuedJob.objects.get()
    assert job.status == JobStatus.DONE
    assert job.attempts == 1
    assert job.finished_at is not None


def test_arguments_keep_their_types_as_with_celery() -> None:
    day = datetime.date(2026, 12, 28)
    jobs.enqueue(note, day)

    jobs.run_pending()

    assert [(day,)] == CALLS


def test_a_rolled_back_change_queues_nothing() -> None:
    with pytest.raises(RuntimeError), transaction.atomic():
        jobs.enqueue(note)
        raise RuntimeError

    assert not QueuedJob.objects.exists()


def test_a_failure_is_recorded_and_later_jobs_still_run() -> None:
    jobs.enqueue(explode)
    jobs.enqueue(note, "after")

    assert jobs.run_pending() == {"done": 1, "failed": 1}

    failed = QueuedJob.objects.get(task=explode.name)
    assert failed.status == JobStatus.FAILED
    assert "RuntimeError: boom" in failed.error
    assert CALLS == [("after",)]


def test_an_unknown_task_fails_instead_of_stopping_the_queue() -> None:
    QueuedJob.objects.create(task="gone.task", payload='{"args": [], "kwargs": {}}')

    assert jobs.run_pending() == {"done": 0, "failed": 1}


def test_no_new_job_starts_after_the_time_budget(settings: Any) -> None:
    settings.MKCL_JOBS_MAX_SECONDS = 0
    jobs.enqueue(note)

    jobs.run_pending()

    assert QueuedJob.objects.get().status == JobStatus.PENDING


@pytest.mark.parametrize(
    ("attempts", "status", "calls"),
    [(1, JobStatus.DONE, 1), (jobs.MAX_ATTEMPTS, JobStatus.FAILED, 0)],
)
def test_a_job_whose_runner_died_is_retried_a_limited_number_of_times(
    attempts: int, status: str, calls: int
) -> None:
    jobs.enqueue(note)
    QueuedJob.objects.update(status=JobStatus.RUNNING, attempts=attempts)

    jobs.run_pending()

    assert QueuedJob.objects.get().status == status
    assert len(CALLS) == calls


def test_old_finished_jobs_are_pruned() -> None:
    old = timezone.now() - datetime.timedelta(days=40)
    for status in (JobStatus.DONE, JobStatus.FAILED):
        QueuedJob.objects.create(task="x", status=status, finished_at=old)

    jobs.run_pending()

    assert not QueuedJob.objects.exists()


def test_a_second_runner_does_nothing_while_one_holds_the_lock(settings: Any) -> None:
    settings.CELERY_BEAT_SCHEDULE = every(60)
    jobs.enqueue(note)
    other = connections.create_connection(DEFAULT_DB_ALIAS)
    try:
        with other.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_lock(%s)", [jobs.RUNNER_LOCK_ID])

        assert jobs.run_pending() is None
        assert CALLS == []
    finally:
        other.close()  # Closing releases the lock, as a dead process would.

    assert jobs.run_pending() == {"done": 2, "failed": 0}


def test_a_periodic_job_runs_only_when_due(settings: Any) -> None:
    settings.CELERY_BEAT_SCHEDULE = every(900)

    jobs.run_pending()
    jobs.run_pending()
    assert CALLS == [("tick",)]

    run = PeriodicJobRun.objects.get(name="tick")
    assert run.last_run_at.second == 0
    run.last_run_at -= datetime.timedelta(seconds=840)
    run.save()
    jobs.run_pending()
    assert len(CALLS) == 1

    run.last_run_at -= datetime.timedelta(seconds=60)
    run.save()
    jobs.run_pending()
    assert len(CALLS) == 2


def test_a_crontab_schedule_is_honoured(settings: Any) -> None:
    daily = crontab(hour=3, minute=0)
    settings.CELERY_BEAT_SCHEDULE = {
        "nightly": {"task": note.name, "schedule": daily},
    }
    jobs.run_pending()
    jobs.run_pending()
    assert len(CALLS) == 1

    PeriodicJobRun.objects.update(
        last_run_at=timezone.now() - datetime.timedelta(days=2)
    )
    jobs.run_pending()
    assert len(CALLS) == 2


def test_a_failing_periodic_job_is_recorded_and_waits_for_its_next_turn(
    settings: Any,
) -> None:
    settings.CELERY_BEAT_SCHEDULE = every(900, explode.name)
    settings.CELERY_BEAT_SCHEDULE["tick"]["args"] = ()

    assert jobs.run_pending() == {"done": 0, "failed": 1}
    assert jobs.run_pending() == {"done": 0, "failed": 0}

    assert "boom" in PeriodicJobRun.objects.get().last_error


def test_the_real_schedule_removes_expired_uploads(settings: Any) -> None:
    settings.CELERY_BEAT_SCHEDULE = {
        "cleanup-expired-uploads": {
            "task": "apps.core.tasks.cleanup_expired_uploads",
            "schedule": 900.0,
        }
    }
    user = User.objects.create_user("nora")
    UploadSession.objects.create(
        user=user,
        name="a.pdf",
        size=1,
        sha256="0" * 64,
        kind="pdf",
        part_size=1,
        part_count=1,
        created_at=timezone.now() - datetime.timedelta(days=1),
    )

    jobs.run_pending()

    assert not UploadSession.objects.exists()


def test_the_command_is_silent_when_idle_and_counts_when_it_works() -> None:
    idle, busy = StringIO(), StringIO()
    call_command("run_jobs", stdout=idle)
    jobs.enqueue(note)
    call_command("run_jobs", stdout=busy)

    assert idle.getvalue() == ""
    assert busy.getvalue().strip() == "done=1 failed=0"


def test_the_command_refuses_under_celery(settings: Any) -> None:
    settings.MKCL_JOBS_BACKEND = "celery"

    with pytest.raises(CommandError):
        call_command("run_jobs")


def test_under_celery_the_task_is_sent_after_the_commit(
    settings: Any, django_capture_on_commit_callbacks: Any
) -> None:
    settings.MKCL_JOBS_BACKEND = "celery"

    with django_capture_on_commit_callbacks(execute=True):
        jobs.enqueue(note, "celery")
        assert CALLS == []

    assert CALLS == [("celery",)]
    assert not QueuedJob.objects.exists()


def test_an_unknown_backend_is_refused(settings: Any) -> None:
    settings.MKCL_JOBS_BACKEND = "thread"

    with pytest.raises(ImproperlyConfigured):
        jobs.enqueue(note)
