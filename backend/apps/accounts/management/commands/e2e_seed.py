"""Creates or resets the accounts the end-to-end tests sign in with (D-078).

Development only. Prints their fresh passwords as JSON, and nothing else.
"""

import json
import secrets
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.access.models import Role, RoleAssignment
from apps.accounts import services
from apps.accounts.models import User


class Command(BaseCommand):
    help = "Create or reset the end-to-end test accounts (development only)."

    def handle(self, *args: Any, **options: Any) -> None:
        if not settings.DEBUG:
            raise CommandError("e2e_seed only runs in development (DEBUG).")

        with transaction.atomic():
            admin, admin_password = _reset("e2e_admin", superuser=True)
            barcode, barcode_password = _reset("e2e_barcode", superuser=False)
            RoleAssignment.objects.filter(user__in=[admin, barcode]).delete()
            RoleAssignment.objects.create(
                user=barcode, role=Role.objects.get(key="barcode_manager")
            )

        accounts = {
            "admin": {"username": admin.username, "password": admin_password},
            "barcode": {"username": barcode.username, "password": barcode_password},
        }
        # Indented, because the file it ends up in is held to the project formatting.
        self.stdout.write(json.dumps(accounts, indent=2))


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
