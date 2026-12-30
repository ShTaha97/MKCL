from celery import shared_task


@shared_task
def run_bulk_job(job_id: int) -> None:
    """Bulk final approval or restamp (queued by `apps.barcode.bulk.start`)."""
    from .bulk import run

    run(job_id)
