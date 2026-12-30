"""Background jobs under either backend (D-111). One setting chooses.

`MKCL_JOBS_BACKEND`:
- `celery` (Docker/VPS): Celery workers and beat.
- `cron` (cPanel): no long-running process. Queued jobs are rows in `QueuedJob`;
  a cron job calls `manage.py run_jobs` every minute, which also runs the
  `CELERY_BEAT_SCHEDULE` entries that are due.

Modules define tasks with `@shared_task` as usual and queue them with `enqueue`,
never with `.delay()`. Work small enough for a request calls the service directly.
A task may run more than once (a runner can be killed half way), so it must be
idempotent.
"""

import logging
import traceback
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import timedelta
from typing import Any, ParamSpec, TypeVar

from celery import Task
from celery.schedules import BaseSchedule, schedule
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.db import connection, transaction
from django.utils import timezone
from kombu.utils import json

from apps.core.models import JobStatus, PeriodicJobRun, QueuedJob
from config.celery import app

logger = logging.getLogger(__name__)
P = ParamSpec("P")
R = TypeVar("R")

CELERY = "celery"
CRON = "cron"
# PostgreSQL advisory lock held by the one active runner ("MKCL" in ASCII). The
# server releases it if the process dies, so it can never stay stuck.
RUNNER_LOCK_ID = 0x4D4B434C
# A job whose runner died is tried again until it has been started this often.
# Generous: a shared host may cut a long job off, and each run takes it further.
MAX_ATTEMPTS = 20
ERROR_MAX_LENGTH = 4000
KEEP_DONE = timedelta(days=7)
KEEP_FAILED = timedelta(days=30)


def backend() -> str:
    value: str = settings.MKCL_JOBS_BACKEND
    if value not in (CELERY, CRON):
        raise ImproperlyConfigured("MKCL_JOBS_BACKEND must be 'celery' or 'cron'.")
    return value


def enqueue(task: "Task[P, R]", /, *args: P.args, **kwargs: P.kwargs) -> None:
    """Runs `task` in the background, after the current transaction commits.

    The arguments must be JSON-serialisable, under both backends.
    """
    if backend() == CELERY:
        transaction.on_commit(lambda: task.delay(*args, **kwargs))
        return
    # The row is part of the caller's transaction: a rollback drops the job too.
    QueuedJob.objects.create(
        task=task.name, payload=json.dumps({"args": args, "kwargs": kwargs})
    )


def run_pending() -> dict[str, int] | None:
    """One pass of the cron runner. None if another runner is still at work."""
    with _runner_lock() as locked:
        if not locked:
            return None
        # Loads every app's tasks.py, as a Celery worker does on start.
        app.loader.import_default_modules()
        deadline = timezone.now() + timedelta(seconds=settings.MKCL_JOBS_MAX_SECONDS)
        _recover_interrupted()
        counts = {"done": 0, "failed": 0}
        _run_periodic(counts)
        _run_queued(counts, deadline)
        _prune()
        return counts


@contextmanager
def _runner_lock() -> Iterator[bool]:
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_try_advisory_lock(%s)", [RUNNER_LOCK_ID])
        row = cursor.fetchone()
    locked = bool(row and row[0])
    try:
        yield locked
    finally:
        if locked:
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_advisory_unlock(%s)", [RUNNER_LOCK_ID])


def _execute(name: str, args: list[Any], kwargs: dict[str, Any]) -> str:
    """Runs a registered task here. Returns "" or the traceback of its failure."""
    try:
        app.tasks[name].apply(args=tuple(args), kwargs=kwargs, throw=True)
    except Exception:
        logger.exception("Job %s failed", name)
        return traceback.format_exc()[-ERROR_MAX_LENGTH:]
    return ""


def _schedule(value: Any) -> BaseSchedule:
    """A `CELERY_BEAT_SCHEDULE` entry's timing: seconds, a timedelta or a crontab."""
    if isinstance(value, BaseSchedule):
        return value
    if not isinstance(value, timedelta):
        value = timedelta(seconds=value)
    return schedule(value, app=app)


def _run_periodic(counts: dict[str, int]) -> None:
    for name, entry in settings.CELERY_BEAT_SCHEDULE.items():
        planned = _schedule(entry["schedule"])
        # Cron starts on the minute; keeping the seconds would make every interval
        # one minute longer.
        started = timezone.now().replace(second=0, microsecond=0)
        last = PeriodicJobRun.objects.filter(name=name).first()
        if last and planned.remaining_estimate(last.last_run_at) > timedelta(0):
            continue
        error = _execute(
            entry["task"], list(entry.get("args", ())), dict(entry.get("kwargs", {}))
        )
        PeriodicJobRun.objects.update_or_create(
            name=name, defaults={"last_run_at": started, "last_error": error}
        )
        counts["failed" if error else "done"] += 1


def _run_queued(counts: dict[str, int], deadline: Any) -> None:
    """Oldest first. No new job is started after the deadline."""
    while timezone.now() < deadline:
        job = QueuedJob.objects.filter(status=JobStatus.PENDING).order_by("pk").first()
        if job is None:
            return
        job.status = JobStatus.RUNNING
        job.attempts += 1
        job.started_at = timezone.now()
        job.save(update_fields=["status", "attempts", "started_at"])

        payload = json.loads(job.payload)
        job.error = _execute(job.task, payload["args"], payload["kwargs"])
        job.status = JobStatus.FAILED if job.error else JobStatus.DONE
        job.finished_at = timezone.now()
        job.save(update_fields=["status", "error", "finished_at"])
        counts["failed" if job.error else "done"] += 1


def _recover_interrupted() -> None:
    """Only the lock holder runs jobs, so a "running" row has lost its runner."""
    interrupted = QueuedJob.objects.filter(status=JobStatus.RUNNING)
    interrupted.filter(attempts__gte=MAX_ATTEMPTS).update(
        status=JobStatus.FAILED,
        finished_at=timezone.now(),
        error="The runner stopped before the job finished, too many times.",
    )
    interrupted.update(status=JobStatus.PENDING)


def _prune() -> None:
    now = timezone.now()
    QueuedJob.objects.filter(
        status=JobStatus.DONE, finished_at__lt=now - KEEP_DONE
    ).delete()
    QueuedJob.objects.filter(
        status=JobStatus.FAILED, finished_at__lt=now - KEEP_FAILED
    ).delete()
