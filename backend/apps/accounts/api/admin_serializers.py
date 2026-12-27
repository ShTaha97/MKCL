"""The shapes of the users admin API. Rules live in `apps.accounts.services`."""

from typing import Any

from django.utils.translation import gettext_lazy as _
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.access.checks import may_manage
from apps.access.models import Role
from apps.accounts import services
from apps.accounts.models import User, normalize_identifier, username_validator


def _taken() -> serializers.ValidationError:
    return serializers.ValidationError(
        _("This value is already in use."), code="unique"
    )


class UserRoleNameSerializer(serializers.ModelSerializer[Role]):
    class Meta:
        model = Role
        fields = ["id", "name_en", "name_ar"]
        read_only_fields = fields


class UserAdminSerializer(serializers.ModelSerializer[User]):
    """An account as an administrator sees it."""

    # Lists must prefetch `roles__permissions`, and the context carry the request.

    roles = serializers.SerializerMethodField()
    manageable = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "display_name",
            "email",
            "mobile",
            "barcode_display_name",
            "is_active",
            "is_superuser",
            "must_change_password",
            "last_login",
            "date_joined",
            "roles",
            "manageable",
        ]
        read_only_fields = fields

    def get_manageable(self, user: User) -> bool:
        """Whether the viewer may change this account (D-075)."""
        return may_manage(self.context["request"].user, user)

    @extend_schema_field(UserRoleNameSerializer(many=True))
    def get_roles(self, user: User) -> list[dict[str, Any]]:
        # Sorted here so that the prefetch is used.
        roles = sorted(user.roles.all(), key=lambda role: role.name_en)
        return list(UserRoleNameSerializer(roles, many=True).data)


class UserUpdateSerializer(serializers.Serializer[User]):
    """The details an administrator may edit. The username is fixed (D-074)."""

    display_name = serializers.CharField(max_length=150)
    email = serializers.EmailField(max_length=254, required=False, allow_blank=True)
    mobile = serializers.CharField(max_length=32, required=False, allow_blank=True)
    barcode_display_name = serializers.CharField(
        max_length=150, required=False, allow_blank=True
    )

    def validate_email(self, value: str) -> str:
        own = self.instance.pk if isinstance(self.instance, User) else None
        if services.email_taken(value, exclude=own):
            raise _taken()
        return normalize_identifier(value)


class UserCreateSerializer(UserUpdateSerializer):
    """A new account."""

    username = serializers.CharField(max_length=31)
    roles = serializers.PrimaryKeyRelatedField(
        many=True, required=False, queryset=Role.objects.all()
    )

    def validate_username(self, value: str) -> str:
        # Checked after lowercasing, which is how it is stored.
        value = normalize_identifier(value)
        username_validator(value)
        if services.username_taken(value):
            raise _taken()
        return value


class UserFilterSerializer(serializers.Serializer[Any]):
    """The query parameters of the list."""

    q = serializers.CharField(
        required=False,
        allow_blank=True,
        help_text="Part of the username, display name, e-mail or mobile.",
    )
    # Not a BooleanField: that reads a missing query parameter as False.
    active = serializers.ChoiceField(choices=["true", "false"], required=False)


class RoleOptionSerializer(serializers.Serializer[Any]):
    id = serializers.IntegerField()
    name_en = serializers.CharField()
    name_ar = serializers.CharField()
    assignable = serializers.BooleanField()


class TemporaryPasswordSerializer(serializers.Serializer[Any]):
    temporary_password = serializers.CharField()


class UserCreatedSerializer(TemporaryPasswordSerializer):
    user = UserAdminSerializer()
