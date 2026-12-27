from celery import shared_task

from apps.core import uploads


@shared_task
def ping() -> str:
    """Smoke-test task: proves that a task can be queued and run."""
    return "pong"


@shared_task
def cleanup_expired_uploads() -> int:
    """Run by beat: removes unfinished uploads that have expired."""
    return uploads.cleanup_expired_uploads()
