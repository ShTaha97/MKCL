from typing import Any

from django.utils import timezone
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.accounts.models import User
from apps.core.models import StoredFile
from apps.master.api.serializers import CustomerWriteSerializer

from .. import services
from ..departments import DEPARTMENTS
from ..labsettings import SPECS
from ..models import Alert, InboxItem, InboxStatus, LabTemplate, Task


class PersonSerializer(serializers.ModelSerializer[User]):
    class Meta:
        model = User
        fields = ["id", "display_name"]


class TaskSerializer(serializers.ModelSerializer[Task]):
    assignee = PersonSerializer(read_only=True, allow_null=True)
    from_label = serializers.CharField(read_only=True)
    link_type = serializers.SerializerMethodField()
    overdue = serializers.SerializerMethodField()

    class Meta:
        model = Task
        fields = [
            "id",
            "kind",
            "text",
            "assignee",
            "audience",
            "from_label",
            "due",
            "overdue",
            "link_type",
            "link_id",
            "stage",
            "created_at",
            "done_at",
            "closed_automatically",
        ]

    @extend_schema_field(serializers.CharField())
    def get_link_type(self, task: Task) -> str:
        return task.link_type.model if task.link_type_id and task.link_type else ""

    @extend_schema_field(serializers.BooleanField())
    def get_overdue(self, task: Task) -> bool:
        return bool(
            task.done_at is None
            and task.due is not None
            and task.due < timezone.localdate()
        )


class TaskFilterSerializer(serializers.Serializer[Any]):
    scope = serializers.ChoiceField(
        choices=["mine", "team", "done"],
        default="mine",
        help_text="mine: my open tasks; team: others' open tasks (managers); "
        "done: finished tasks I may see, newest first.",
    )


class TaskAssignSerializer(serializers.Serializer[Any]):
    assignee = serializers.PrimaryKeyRelatedField(queryset=User.objects.all())
    text = serializers.CharField(max_length=500)
    due = serializers.DateField(required=False, allow_null=True)


class AlertSerializer(serializers.ModelSerializer[Alert]):
    department_label = serializers.SerializerMethodField()
    red = serializers.SerializerMethodField()

    class Meta:
        model = Alert
        fields = [
            "id",
            "department",
            "department_label",
            "level",
            "text",
            "link",
            "since",
            "red",
        ]

    @extend_schema_field(serializers.CharField())
    def get_department_label(self, alert: Alert) -> str:
        return DEPARTMENTS.get(alert.department, alert.department)

    @extend_schema_field(serializers.BooleanField())
    def get_red(self, alert: Alert) -> bool:
        return services.is_red(alert)


class TodayCardSerializer(serializers.Serializer[Any]):
    kind = serializers.CharField()

    def get_fields(self) -> dict[str, serializers.Field[Any, Any, Any, Any]]:
        fields = super().get_fields()
        # Declared here: a class attribute named "data" would hide Serializer.data.
        fields["data"] = serializers.DictField(required=False)
        return fields


class TodaySerializer(serializers.Serializer[Any]):
    alerts = AlertSerializer(many=True)
    my_tasks = TaskSerializer(many=True)
    team_tasks = TaskSerializer(
        many=True, allow_null=True, help_text="Null for people who are not managers."
    )
    cards = TodayCardSerializer(many=True)


class SuggestionSerializer(serializers.Serializer[Any]):
    customer_name = serializers.CharField(max_length=300, allow_blank=True)
    mobile = serializers.CharField(max_length=300, allow_blank=True)
    city = serializers.CharField(max_length=300, allow_blank=True)
    district = serializers.CharField(max_length=300, allow_blank=True)
    plan = serializers.CharField(max_length=300, allow_blank=True)
    plot = serializers.CharField(max_length=300, allow_blank=True)
    service = serializers.CharField(max_length=300, allow_blank=True)
    notes = serializers.CharField(max_length=300, allow_blank=True)


class CustomerRefSerializer(serializers.Serializer[Any]):
    id = serializers.IntegerField()
    code = serializers.CharField()
    name = serializers.CharField()


class InboxItemSerializer(serializers.ModelSerializer[InboxItem]):
    suggestion = SuggestionSerializer(allow_null=True, source="suggestion_or_none")
    customer = CustomerRefSerializer(allow_null=True, read_only=True)
    created_by = PersonSerializer(read_only=True, allow_null=True)
    handled_by = PersonSerializer(read_only=True, allow_null=True)

    class Meta:
        model = InboxItem
        fields = [
            "id",
            "text",
            "sender_name",
            "sender_phone",
            "status",
            "suggestion",
            "suggested_by_ai",
            "customer",
            "is_trial",
            "created_at",
            "created_by",
            "handled_at",
            "handled_by",
        ]


class InboxFilterSerializer(serializers.Serializer[Any]):
    status = serializers.ChoiceField(
        choices=InboxStatus.choices, default=InboxStatus.NEW
    )


class InboxCreateSerializer(serializers.Serializer[Any]):
    text = serializers.CharField(max_length=5000)
    sender_name = serializers.CharField(
        max_length=150, required=False, allow_blank=True
    )
    sender_phone = serializers.CharField(
        max_length=32, required=False, allow_blank=True
    )
    is_trial = serializers.BooleanField(required=False, default=False)
    client_uuid = serializers.UUIDField(
        required=False,
        help_text="Optional: the same id sent again returns the first item "
        "(or send the Idempotency-Key header).",
    )


class InboxUpdateSerializer(serializers.Serializer[Any]):
    sender_name = serializers.CharField(
        max_length=150, required=False, allow_blank=True
    )
    sender_phone = serializers.CharField(
        max_length=32, required=False, allow_blank=True
    )
    suggestion = SuggestionSerializer(required=False)


class InboxCustomerSerializer(CustomerWriteSerializer):
    """The master customer fields (P2-T02)."""


class SettingSpecSerializer(serializers.Serializer[Any]):
    key = serializers.CharField()
    kind = serializers.CharField()
    group = serializers.CharField()
    default = serializers.JSONField()
    value = serializers.JSONField()
    minimum = serializers.FloatField(allow_null=True)
    maximum = serializers.FloatField(allow_null=True)
    choices = serializers.ListField(child=serializers.CharField())


def setting_rows(values: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {
            "key": spec.key,
            "kind": spec.kind,
            "group": spec.group,
            "default": spec.default,
            "value": values[spec.key],
            "minimum": spec.minimum,
            "maximum": spec.maximum,
            "choices": list(spec.choices),
        }
        for spec in SPECS
    ]


class SettingsWriteSerializer(serializers.Serializer[Any]):
    values = serializers.DictField(
        child=serializers.JSONField(), help_text="key -> new value."
    )


class TemplateSerializer(serializers.ModelSerializer[LabTemplate]):
    file_name = serializers.CharField(source="file.name", read_only=True)
    size = serializers.IntegerField(source="file.size", read_only=True)
    kind = serializers.CharField(source="file.kind", read_only=True)
    created_by = PersonSerializer(read_only=True, allow_null=True)

    class Meta:
        model = LabTemplate
        fields = [
            "id",
            "name",
            "notes",
            "file_name",
            "size",
            "kind",
            "created_at",
            "created_by",
        ]


class TemplateCreateSerializer(serializers.Serializer[Any]):
    name = serializers.CharField(max_length=150)
    notes = serializers.CharField(max_length=500, required=False, allow_blank=True)
    file = serializers.PrimaryKeyRelatedField(
        queryset=StoredFile.objects.all(),
        help_text="A finished upload (POST /uploads/, kind xlsx or pdf).",
    )


class TrialCountsSerializer(serializers.Serializer[Any]):
    counts = serializers.DictField(child=serializers.IntegerField())


class TrialDeleteSerializer(serializers.Serializer[Any]):
    confirm = serializers.CharField(max_length=20, help_text="The word حذف.")


class TrialDeletedSerializer(serializers.Serializer[Any]):
    deleted = serializers.DictField(child=serializers.IntegerField())
