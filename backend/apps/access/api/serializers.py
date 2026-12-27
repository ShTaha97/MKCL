from typing import Any

from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from apps.access.models import Permission, Role


class PermissionSerializer(serializers.ModelSerializer[Permission]):
    class Meta:
        model = Permission
        fields = ["code", "module", "label_en", "label_ar"]


class RoleSerializer(serializers.ModelSerializer[Role]):
    """A role as read. Needs `user_count` annotated on the instance."""

    permissions = serializers.SerializerMethodField()
    user_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Role
        fields = [
            "id",
            "key",
            "name_en",
            "name_ar",
            "description",
            "is_seeded",
            "legacy_key",
            "permissions",
            "user_count",
        ]
        read_only_fields = fields

    def get_permissions(self, role: Role) -> list[str]:
        # Filtered here, not in the query, so that the prefetch is used.
        return sorted(p.code for p in role.permissions.all() if p.is_active)


class RoleWriteSerializer(serializers.ModelSerializer[Role]):
    """What an admin may set. Saving is done by `services.save_role`."""

    permissions = serializers.ListField(child=serializers.CharField())

    class Meta:
        model = Role
        fields = ["name_en", "name_ar", "description", "permissions"]

    def validate_permissions(self, value: list[str]) -> list[Permission]:
        codes = set(value)
        found = list(Permission.objects.filter(code__in=codes, is_active=True))
        unknown = codes - {p.code for p in found}
        if unknown:
            raise serializers.ValidationError(
                _("Unknown permission codes: %(codes)s")
                % {"codes": ", ".join(sorted(unknown))},
                code="unknown_permission",
            )
        return found


class UserRolesSerializer(serializers.Serializer[Any]):
    roles = serializers.PrimaryKeyRelatedField(many=True, queryset=Role.objects.all())
