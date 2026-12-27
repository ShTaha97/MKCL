from rest_framework import serializers

from apps.notifications.models import Notification


class NotificationSerializer(serializers.ModelSerializer[Notification]):
    params = serializers.DictField(read_only=True)
    read = serializers.SerializerMethodField()

    class Meta:
        model = Notification
        fields = [
            "id",
            "kind",
            "params",
            "target_type",
            "target_id",
            "created_at",
            "read",
        ]

    def get_read(self, notification: Notification) -> bool:
        return notification.read_at is not None


class UnreadCountSerializer(serializers.Serializer[dict[str, int]]):
    unread = serializers.IntegerField()


class ReadAllSerializer(serializers.Serializer[None]):
    """Optional: mark only up to the newest notification the screen showed."""

    up_to = serializers.IntegerField(required=False, min_value=1)
