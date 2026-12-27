"""Re-encrypts stored secrets after a new key was put first (D-053)."""

from typing import Any

from django.core.management.base import BaseCommand, CommandError

from apps.core.secrets import SecretUnreadable, rotate_secrets


class Command(BaseCommand):
    help = "Re-encrypt every stored secret with the first key of MKCL_SECRETS_KEY."

    def handle(self, *args: Any, **options: Any) -> None:
        try:
            count = rotate_secrets()
        except SecretUnreadable as error:
            raise CommandError(
                f"No configured key opens the secret '{error}'. Nothing was changed."
            ) from error
        self.stdout.write(self.style.SUCCESS(f"Re-encrypted {count} secret(s)."))
