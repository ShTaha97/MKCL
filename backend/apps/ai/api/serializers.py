from typing import Any

from rest_framework import serializers

MODEL_REGEX = r"^[a-z0-9][a-z0-9._:@/-]{1,99}$"


class AiStatusSerializer(serializers.Serializer[Any]):
    configured = serializers.BooleanField(help_text="Whether a key is set (D-124).")


class AiSettingsSerializer(serializers.Serializer[Any]):
    """The settings as admins see them. The key itself is never returned."""

    has_key = serializers.BooleanField()
    model = serializers.CharField()
    default_model = serializers.CharField()
    updated_at = serializers.DateTimeField(allow_null=True)


class AiSettingsWriteSerializer(serializers.Serializer[Any]):
    model = serializers.RegexField(MODEL_REGEX, max_length=100, required=False)
    api_key = serializers.CharField(
        max_length=500,
        min_length=10,
        required=False,
        write_only=True,
        trim_whitespace=True,
        help_text="A new key replaces the stored one. Never returned.",
    )


class AiTestSerializer(serializers.Serializer[Any]):
    model = serializers.CharField()
