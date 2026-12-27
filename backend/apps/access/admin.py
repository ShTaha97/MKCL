"""Read-only: changes go through `services`, which enforces D-050 and D-051."""

from typing import TYPE_CHECKING, Any

from django.contrib import admin
from django.http import HttpRequest

from .models import Permission, Role, RoleAssignment

# The stubs make `ModelAdmin` generic; the real class cannot be subscripted.
if TYPE_CHECKING:
    BaseModelAdmin = admin.ModelAdmin[Any]
else:
    BaseModelAdmin = admin.ModelAdmin


class ReadOnlyAdmin(BaseModelAdmin):
    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False


@admin.register(Permission)
class PermissionAdmin(ReadOnlyAdmin):
    list_display = ("code", "module", "label_en", "is_active")
    list_filter = ("module", "is_active")
    search_fields = ("code", "label_en", "label_ar")


@admin.register(Role)
class RoleAdmin(ReadOnlyAdmin):
    list_display = ("name_en", "name_ar", "key", "is_seeded")
    search_fields = ("name_en", "name_ar", "key")


@admin.register(RoleAssignment)
class RoleAssignmentAdmin(ReadOnlyAdmin):
    list_display = ("user", "role", "assigned_by", "assigned_at")
    list_select_related = ("user", "role", "assigned_by")
