"""Creates an administrator. There is no web setup page (D-038)."""

import getpass
import os
from typing import Any

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import transaction

from apps.accounts.models import User, normalize_identifier
from apps.core import audit

ENVIRONMENT_VARIABLE = "MKCL_ADMIN_PASSWORD"


class Command(BaseCommand):
    help = "Create an administrator account."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--username", required=True)
        parser.add_argument("--email", default="")
        parser.add_argument("--display-name", required=True)
        parser.add_argument(
            "--no-input",
            action="store_false",
            dest="interactive",
            help=f"Read the password from the {ENVIRONMENT_VARIABLE} variable.",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        user = User(
            username=normalize_identifier(options["username"]),
            email=normalize_identifier(options["email"]),
            display_name=options["display_name"].strip(),
            is_active=True,
            is_staff=True,
            is_superuser=True,
            must_change_password=False,
        )
        if not user.display_name:
            raise CommandError("The display name must not be empty.")

        with transaction.atomic():
            # Checked before asking for a password, so that typing is not wasted.
            try:
                user.full_clean(exclude=["password"])
            except ValidationError as error:
                raise CommandError(
                    "; ".join(
                        f"{field}: {' '.join(messages)}"
                        for field, messages in error.message_dict.items()
                    )
                ) from error

            password = self._read_password(interactive=options["interactive"])
            try:
                validate_password(password, user)
            except ValidationError as error:
                raise CommandError(" ".join(error.messages)) from error

            user.set_password(password)
            user.save(force_insert=True)
            audit.record(
                "accounts.superuser.created", target=user, meta={"via": "command"}
            )

        self.stdout.write(
            self.style.SUCCESS(f"Administrator '{user.username}' created.")
        )

    def _read_password(self, *, interactive: bool) -> str:
        if not interactive:
            password = os.environ.get(ENVIRONMENT_VARIABLE)
            if not password:
                raise CommandError(f"Set {ENVIRONMENT_VARIABLE} to use --no-input.")
            return password

        password = getpass.getpass("Password: ")
        if getpass.getpass("Password (again): ") != password:
            raise CommandError("The two passwords do not match.")
        return password
