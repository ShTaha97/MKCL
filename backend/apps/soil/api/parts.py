"""Serializers shared by the field and office shapes of the soil API."""

from typing import Any

from rest_framework import serializers

from ..models import SptReading, SptSkip


class SoilSptSerializer(serializers.ModelSerializer[SptReading]):
    n = serializers.IntegerField(source="n_value", read_only=True, allow_null=True)
    skip = serializers.ChoiceField(
        choices=SptSkip.choices, required=False, allow_blank=True
    )

    class Meta:
        model = SptReading
        fields = [
            "depth_from",
            "depth_to",
            "n1",
            "n2",
            "n3",
            "n",
            "skip",
            "skip_blows",
            "skip_cm",
            "skip_text",
        ]


class SoilMissingSerializer(serializers.Serializer[Any]):
    code = serializers.CharField()
    text = serializers.CharField()
    borehole = serializers.CharField()
