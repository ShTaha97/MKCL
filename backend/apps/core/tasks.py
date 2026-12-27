from celery import shared_task


@shared_task
def ping() -> str:
    """Smoke-test task: proves that a task can be queued and run."""
    return "pong"
