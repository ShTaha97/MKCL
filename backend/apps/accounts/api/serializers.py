from typing import Any

from django.contrib.auth.password_validation import validate_password
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from apps.access.checks import codes_for
from apps.accounts.models import User


class CurrentUserSerializer(serializers.Serializer[User]):
    """The signed-in user, as the frontend sees them."""

    id = serializers.IntegerField(read_only=True)
    username = serializers.CharField(read_only=True)
    display_name = serializers.CharField(read_only=True)
    email = serializers.CharField(read_only=True)
    is_admin = serializers.BooleanField(source="is_superuser", read_only=True)
    must_change_password = serializers.BooleanField(read_only=True)
    # Sorted codes, for the frontend's menus. The server checks them again (D-003).
    permissions = serializers.SerializerMethodField()

    def get_permissions(self, user: User) -> list[str]:
        return sorted(codes_for(user))


class LoginSerializer(serializers.Serializer[Any]):
    login = serializers.CharField(max_length=254, help_text="Username or e-mail.")
    # Never trimmed: spaces are part of a password.
    password = serializers.CharField(trim_whitespace=False, write_only=True)


class PasswordChangeSerializer(serializers.Serializer[User]):
    """Needs the signed-in user as `instance`."""

    current_password = serializers.CharField(trim_whitespace=False, write_only=True)
    new_password = serializers.CharField(trim_whitespace=False, write_only=True)

    def validate_current_password(self, value: str) -> str:
        if not self._user.check_password(value):
            raise serializers.ValidationError(
                _("The current password is wrong."), code="wrong_password"
            )
        return value

    def validate_new_password(self, value: str) -> str:
        if self._user.check_password(value):
            raise serializers.ValidationError(
                _("The new password must differ from the current one."),
                code="password_unchanged",
            )
        # Django's error codes (password_too_short …) reach the response as is.
        validate_password(value, self._user)
        return value

    @property
    def _user(self) -> User:
        if not isinstance(self.instance, User):
            raise TypeError("PasswordChangeSerializer needs a user instance.")
        return self.instance
