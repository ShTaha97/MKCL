from typing import Any

from django.core.management.base import BaseCommand, CommandParser

from apps.access.topup import roles_topup


class Command(BaseCommand):
    help = (
        "Add the default roles' missing permission codes to the built-in roles. "
        "Add-only: never removes a code, never touches a custom role (D-143 #8)."
    )

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--dry-run", action="store_true", help="Show what would be added."
        )

    def handle(self, *args: Any, **options: Any) -> None:
        dry_run = bool(options["dry_run"])
        added = roles_topup(dry_run=dry_run)
        if not added:
            self.stdout.write(self.style.SUCCESS("Every built-in role is up to date."))
            return
        verb = "Would add" if dry_run else "Added"
        for key, codes in added.items():
            self.stdout.write(f"{verb} to {key}: {', '.join(codes)}")
        if not dry_run:
            self.stdout.write(self.style.SUCCESS("The built-in roles are topped up."))
