from typing import Any

from rest_framework import serializers

from apps.core.models import StoredFile
from apps.verify.models import ALT_MAX_LENGTH, VerifyPhoto


class PublicPhotoSerializer(serializers.Serializer[Any]):
    id = serializers.IntegerField()
    alt = serializers.CharField()
    url = serializers.CharField()


class VerifiedDetailSerializer(serializers.Serializer[Any]):
    name = serializers.CharField()
    value = serializers.CharField()


class VerifiedSerializer(serializers.Serializer[Any]):
    """Only what the printed stamp already says (spec §4.3): no mobiles, no IDs."""

    number = serializers.CharField()
    type = serializers.CharField()
    project = serializers.CharField()
    customer = serializers.CharField()
    approved_on = serializers.DateField(allow_null=True)
    # A trial record: show «تجريبي — ليس تقريرًا رسميًا» in red (D-139 #4).
    is_trial = serializers.BooleanField()
    # None when there is nothing to download (a level-receipt letter).
    download_url = serializers.CharField(allow_null=True)
    details = VerifiedDetailSerializer(many=True)
    photos = PublicPhotoSerializer(many=True)


class PhotoSerializer(serializers.ModelSerializer[VerifyPhoto]):
    url = serializers.SerializerMethodField()
    name = serializers.CharField(source="file.name", read_only=True)
    size = serializers.IntegerField(source="file.size", read_only=True)

    class Meta:
        model = VerifyPhoto
        fields = ["id", "alt", "position", "is_active", "name", "size", "url"]
        read_only_fields = fields

    def get_url(self, photo: VerifyPhoto) -> str:
        return f"/api/v1/verify/photos/{photo.pk}/image/"


class PhotoCreateSerializer(serializers.Serializer[Any]):
    file = serializers.PrimaryKeyRelatedField(
        queryset=StoredFile.objects.all(),
        help_text="The id of a finished upload (POST /uploads/, kind image).",
    )
    alt = serializers.CharField(
        max_length=ALT_MAX_LENGTH, required=False, allow_blank=True, default=""
    )
    is_active = serializers.BooleanField(required=False, default=True)


class PhotoUpdateSerializer(serializers.Serializer[Any]):
    alt = serializers.CharField(
        max_length=ALT_MAX_LENGTH, required=False, allow_blank=True
    )
    is_active = serializers.BooleanField(required=False)


class PhotoOrderSerializer(serializers.Serializer[Any]):
    ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1), allow_empty=True, max_length=500
    )
