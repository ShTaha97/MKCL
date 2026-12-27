"""Fine-grained permission codes, grouped into roles that users hold (D-003).

These are not Django's `auth.Permission`; `has_perm` is not used by the API.
"""

from typing import TYPE_CHECKING

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

if TYPE_CHECKING:
    from apps.accounts.models import User


class Permission(models.Model):
    """A copy of one catalogue entry, written only by `sync_permissions`."""

    code = models.CharField(_("code"), max_length=100, unique=True)
    module = models.CharField(_("module"), max_length=32)
    label_en = models.CharField(_("English label"), max_length=200)
    label_ar = models.CharField(_("Arabic label"), max_length=200)
    # False once the code has left the catalogue: it then grants nothing.
    is_active = models.BooleanField(_("active"), default=True)

    class Meta:
        verbose_name = _("permission")
        verbose_name_plural = _("permissions")
        ordering = ["code"]

    def __str__(self) -> str:
        return self.code


class Role(models.Model):
    """A named set of permissions, edited by admins."""

    # Set only for seeded roles and never changed: the importer and the sync
    # find them by it.
    key = models.CharField(
        _("key"), max_length=64, null=True, blank=True, unique=True, editable=False
    )
    name_en = models.CharField(_("English name"), max_length=100, unique=True)
    name_ar = models.CharField(_("Arabic name"), max_length=100, unique=True)
    description = models.TextField(_("description"), blank=True)
    is_seeded = models.BooleanField(_("default role"), default=False)
    legacy_key = models.CharField(_("old system flag"), max_length=16, blank=True)
    permissions = models.ManyToManyField(
        Permission, related_name="roles", blank=True, verbose_name=_("permissions")
    )
    users: "models.ManyToManyField[User, RoleAssignment]" = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        through="RoleAssignment",
        through_fields=("role", "user"),
        related_name="roles",
        verbose_name=_("users"),
    )

    class Meta:
        verbose_name = _("role")
        verbose_name_plural = _("roles")
        ordering = ["name_en"]

    def __str__(self) -> str:
        return self.name_en


class RoleAssignment(models.Model):
    """One user holding one role."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="role_assignments",
        verbose_name=_("user"),
    )
    # A role somebody holds cannot be deleted (D-051).
    role = models.ForeignKey(
        Role,
        on_delete=models.PROTECT,
        related_name="assignments",
        verbose_name=_("role"),
    )
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("assigned by"),
    )
    assigned_at = models.DateTimeField(_("assigned at"), auto_now_add=True)

    class Meta:
        verbose_name = _("role assignment")
        verbose_name_plural = _("role assignments")
        constraints = [
            models.UniqueConstraint(
                fields=["user", "role"], name="access_roleassignment_user_role_unique"
            )
        ]

    def __str__(self) -> str:
        return f"{self.user} — {self.role}"
