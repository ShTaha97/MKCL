"""Reading the audit log (GET /api/v1/audit/events/). Nothing here writes."""

from typing import Any

from django.db.models import QuerySet
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import serializers
from rest_framework.generics import ListAPIView

from apps.access.checks import requires
from apps.core.models import AuditEvent


class AuditEventSerializer(serializers.ModelSerializer[AuditEvent]):
    class Meta:
        model = AuditEvent
        fields = [
            "id",
            "at",
            "actor_id",
            "actor_label",
            "action",
            "target_type",
            "target_id",
            "before",
            "after",
            "ip",
            "meta",
        ]
        read_only_fields = fields


class AuditFilterSerializer(serializers.Serializer[Any]):
    """The query parameters."""

    action = serializers.CharField(
        required=False,
        help_text='An exact code, or a prefix ending in "." such as "auth.".',
    )
    actor = serializers.IntegerField(required=False, min_value=1)
    target_type = serializers.CharField(required=False)
    target_id = serializers.CharField(required=False)


@extend_schema_view(
    get=extend_schema(
        operation_id="auditEventsList", parameters=[AuditFilterSerializer]
    )
)
class AuditEventListView(ListAPIView[AuditEvent]):
    permission_classes = [requires("admin.audit.view")]
    serializer_class = AuditEventSerializer

    def get_queryset(self) -> QuerySet[AuditEvent]:
        filters = AuditFilterSerializer(data=self.request.query_params)
        filters.is_valid(raise_exception=True)
        wanted = filters.validated_data

        events = AuditEvent.objects.order_by("-at", "-id")
        if action := wanted.get("action"):
            lookup = "action__startswith" if action.endswith(".") else "action"
            events = events.filter(**{lookup: action})
        if actor := wanted.get("actor"):
            events = events.filter(actor_id=actor)
        if target_type := wanted.get("target_type"):
            events = events.filter(target_type=target_type)
        if target_id := wanted.get("target_id"):
            events = events.filter(target_id=target_id)
        return events
