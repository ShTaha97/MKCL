from typing import Any

from rest_framework import serializers

STATES = ["ok", "error"]


class HealthChecksSerializer(serializers.Serializer[Any]):
    database = serializers.ChoiceField(choices=STATES)
    redis = serializers.ChoiceField(choices=STATES)
    storage = serializers.ChoiceField(choices=STATES)


class HealthSerializer(serializers.Serializer[Any]):
    status = serializers.ChoiceField(choices=STATES)
    checks = HealthChecksSerializer()
