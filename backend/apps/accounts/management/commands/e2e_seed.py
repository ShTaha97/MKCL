"""Creates or resets the accounts the end-to-end tests sign in with (D-078).

Development only. Prints their fresh passwords as JSON, and nothing else.

`--token NUMBER` instead prints the verification token of one end-to-end report
(a barcode report number, a soil project's MG number or a receipt letter's
number): the API never gives a
token out (D-013), and the tests cannot read the QR code.
"""

import json
import secrets
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import transaction

from apps.access.models import Role, RoleAssignment
from apps.accounts import services
from apps.accounts.models import User
from apps.barcode.models import Report
from apps.receipts.models import LevelReceipt
from apps.soil.models import SoilReport

# Account name in the tests -> the seeded role it holds (the admin is a superuser).
ROLE_ACCOUNTS = {
    "barcode": "barcode_manager",
    "engineer": "barcode_engineer",
    "final": "barcode_final_approver",
    # The soil lifecycle (P7): the lab manager runs it, the executive issues.
    "lab": "lab_manager",
    "labfinal": "lab_executive",
    # Level receipts (P8): the technician on site.
    "tech": "receipt_technician",
}


class Command(BaseCommand):
    help = "Create or reset the end-to-end test accounts (development only)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--token", metavar="NUMBER", help="An e2e report's token.")

    def handle(self, *args: Any, **options: Any) -> None:
        if not settings.DEBUG:
            raise CommandError("e2e_seed only runs in development (DEBUG).")
        if options["token"]:
            self._print_token(options["token"])
            return

        accounts = {}
        with transaction.atomic():
            for name in ("admin", *ROLE_ACCOUNTS):
                user, password = _reset(f"e2e_{name}", superuser=name == "admin")
                RoleAssignment.objects.filter(user=user).delete()
                if name in ROLE_ACCOUNTS:
                    role = Role.objects.get(key=ROLE_ACCOUNTS[name])
                    RoleAssignment.objects.create(user=user, role=role)
                accounts[name] = {"username": user.username, "password": password}

        # Indented, because the file it ends up in is held to the project formatting.
        self.stdout.write(json.dumps(accounts, indent=2))

    def _print_token(self, number: str) -> None:
        # Only reports an e2e account added: never a real one's token.
        report = Report.objects.filter(
            number=number, created_by__username__startswith="e2e_"
        ).first()
        if report is not None:
            self.stdout.write(json.dumps({"token": report.token}))
            return
        soil = SoilReport.objects.filter(
            soil_project__mg=number,
            soil_project__created_by__username__startswith="e2e_",
        ).first()
        if soil is not None:
            self.stdout.write(json.dumps({"token": soil.token}))
            return
        receipt = LevelReceipt.objects.filter(
            letter_number=number, created_by__username__startswith="e2e_"
        ).first()
        if receipt is None:
            raise CommandError("No end-to-end report has this number.")
        self.stdout.write(json.dumps({"token": receipt.token}))


def _reset(username: str, *, superuser: bool) -> tuple[User, str]:
    """The account, active and with a new password that ends its old sessions."""
    user = User.objects.filter(username=username).first() or User(username=username)
    user.display_name = username
    user.is_active = True
    user.is_staff = superuser
    user.is_superuser = superuser
    if user.pk is None:
        user.set_unusable_password()
    user.save()
    password = secrets.token_urlsafe(18)
    services.set_password(user, password)
    return user, password
