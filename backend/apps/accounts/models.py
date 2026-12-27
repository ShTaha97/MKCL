from typing import TYPE_CHECKING, Any, ClassVar

from django.contrib.auth.models import AbstractUser, UserManager
from django.core.validators import RegexValidator
from django.db import models
from django.db.models.functions import Lower
from django.utils.translation import gettext_lazy as _

if TYPE_CHECKING:
    from apps.access.models import Role

# `\Z` rather than `$`: `$` would also accept a trailing newline.
username_validator = RegexValidator(
    r"^[a-z][a-z0-9_.-]{2,30}\Z",
    _(
        "Use 3 to 31 characters: lowercase Latin letters, digits, dot, dash or "
        "underscore, starting with a letter."
    ),
)


def normalize_identifier(value: str) -> str:
    """The stored and compared form of a username or e-mail."""
    return value.strip().lower()


class AccountManager(UserManager["User"]):
    def create_user(
        self,
        username: str,
        email: str | None = None,
        password: str | None = None,
        **extra_fields: Any,
    ) -> "User":
        return super().create_user(
            normalize_identifier(username),
            normalize_identifier(email or ""),
            password,
            **extra_fields,
        )

    def create_superuser(
        self,
        username: str,
        email: str | None = None,
        password: str | None = None,
        **extra_fields: Any,
    ) -> "User":
        return super().create_superuser(
            normalize_identifier(username),
            normalize_identifier(email or ""),
            password,
            **extra_fields,
        )

    def get_by_login(self, identifier: str) -> "User":
        """Finds a user by username or e-mail, in any case (sign-in)."""
        value = normalize_identifier(identifier)
        if not value:
            raise self.model.DoesNotExist("Empty sign-in identifier.")
        # Both columns are stored in lowercase, so an exact match ignores case.
        if "@" in value:
            return self.get(email=value)
        return self.get(username=value)


class User(AbstractUser):
    """An account (D-041). Access rights are RBAC roles, not columns (D-042)."""

    # Replaced by `display_name`. Django removes an inherited field that is set to
    # None; the type stubs cannot express that, so the checker does not see it.
    if not TYPE_CHECKING:
        first_name = None
        last_name = None

    username = models.CharField(
        _("username"),
        max_length=31,
        unique=True,
        help_text=username_validator.message,
        validators=[username_validator],
        error_messages={"unique": _("A user with that username already exists.")},
    )
    display_name = models.CharField(_("display name"), max_length=150, blank=True)
    mobile = models.CharField(_("mobile"), max_length=32, blank=True)
    barcode_display_name = models.CharField(
        _("barcode display name"), max_length=150, blank=True
    )
    must_change_password = models.BooleanField(_("must change password"), default=False)
    password_version = models.PositiveIntegerField(_("password version"), default=0)
    legacy_id = models.PositiveIntegerField(
        _("old system id"), null=True, blank=True, unique=True
    )

    objects: ClassVar[AccountManager] = AccountManager()

    if TYPE_CHECKING:
        # The reverse side of `Role.users`, which the type stubs do not find.
        roles: models.Manager[Role]

    class Meta:
        verbose_name = _("user")
        verbose_name_plural = _("users")
        constraints = [
            models.UniqueConstraint(
                Lower("email"),
                condition=~models.Q(email=""),
                name="accounts_user_email_ci_unique",
            )
        ]

    def __str__(self) -> str:
        return self.get_full_name()

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.username = normalize_identifier(self.username)
        self.email = normalize_identifier(self.email)
        super().save(*args, **kwargs)

    def get_full_name(self) -> str:
        return self.display_name or self.username

    def get_short_name(self) -> str:
        return self.get_full_name()
