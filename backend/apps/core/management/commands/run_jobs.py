"""The cPanel job runner (D-111): a cron job calls it every minute."""

from typing import Any

from django.core.management.base import BaseCommand, CommandError

from apps.core import jobs


class Command(BaseCommand):
    help = "Run the due periodic jobs and the queued jobs (cron job backend)."

    def handle(self, *args: Any, **options: Any) -> None:
        if jobs.backend() != jobs.CRON:
            raise CommandError("Jobs run on Celery here (MKCL_JOBS_BACKEND).")
        counts = jobs.run_pending()
        # Silent when there was nothing to do: cron mails whatever is printed.
        if counts and any(counts.values()):
            self.stdout.write(f"done={counts['done']} failed={counts['failed']}")
