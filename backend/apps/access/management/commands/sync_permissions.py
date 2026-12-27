from typing import Any

from django.core.management.base import BaseCommand

from apps.access.sync import sync_permissions


class Command(BaseCommand):
    help = "Copy the permission catalogue and the default roles into the database."

    def handle(self, *args: Any, **options: Any) -> None:
        sync_permissions()
        self.stdout.write(self.style.SUCCESS("Permissions and roles are in sync."))
