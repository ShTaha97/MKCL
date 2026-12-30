"""Every step a new version needs on a host without Docker (D-108).

Safe to run again. It takes no arguments, so it also works from cPanel's
"Execute python script" box.
"""

from typing import Any

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

from apps.core import health


class Command(BaseCommand):
    help = "Migrate, create the cache table, collect static files and check health."

    def handle(self, *args: Any, **options: Any) -> None:
        call_command("migrate", interactive=False, stdout=self.stdout)
        call_command("createcachetable", stdout=self.stdout)
        call_command("collectstatic", interactive=False, stdout=self.stdout)
        results = health.run_checks()
        for name, state in results.items():
            self.stdout.write(f"{name}: {state}")
        if any(state != "ok" for state in results.values()):
            raise CommandError("A health check failed; see the messages above.")
        self.stdout.write(self.style.SUCCESS("Ready. Now restart the application."))
