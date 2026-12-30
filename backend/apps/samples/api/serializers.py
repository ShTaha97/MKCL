"""Shapes of the samples API. Payment is shown only with `lab.money.view`."""

from typing import Any

from rest_framework import serializers

from apps.core.models import StoredFile
from apps.master.models import Customer, Project

from .. import rules, services
from ..models import (
    Delivery,
    ExtraTestRequest,
    MaterialSource,
    PayStatus,
    ReceivedMode,
    Sample,
    SamplePhoto,
    SampleTest,
    SampleType,
    SentBy,
    State,
)


def _name(user: Any) -> str:
    if user is None:
        return ""
    return str(user.display_name or user.username)


class TabChoices:
    ALL = "all"
    INBOX = "inbox"
    MINE = "mine"
    CHOICES = (ALL, INBOX, MINE)


class SampleFilterSerializer(serializers.Serializer[Any]):
    q = serializers.CharField(required=False, allow_blank=True)
    state = serializers.ChoiceField(choices=State.choices, required=False)
    tab = serializers.ChoiceField(choices=TabChoices.CHOICES, required=False)
    is_trial = serializers.BooleanField(required=False, allow_null=True, default=None)


class SampleSerializer(serializers.ModelSerializer[Sample]):
    customer_name = serializers.CharField(source="customer.name", read_only=True)
    type_label = serializers.CharField(source="get_sample_type_display", read_only=True)
    state_label = serializers.CharField(source="get_state_display", read_only=True)
    tests_total = serializers.IntegerField(read_only=True)
    tests_done = serializers.IntegerField(read_only=True)

    class Meta:
        model = Sample
        fields = [
            "id",
            "code",
            "sample_type",
            "type_label",
            "state",
            "state_label",
            "customer",
            "customer_name",
            "project_text",
            "pay_status",
            "is_trial",
            "created_at",
            "tests_total",
            "tests_done",
        ]
        read_only_fields = fields

    def to_representation(self, instance: Sample) -> dict[str, Any]:
        data = dict(super().to_representation(instance))
        if not self.context.get("money"):
            data.pop("pay_status", None)
        return data


class SampleTestSerializer(serializers.ModelSerializer[SampleTest]):
    name = serializers.SerializerMethodField()
    standard = serializers.SerializerMethodField()
    assignee_name = serializers.SerializerMethodField()
    result_name = serializers.SerializerMethodField()

    class Meta:
        model = SampleTest
        fields = [
            "id",
            "key",
            "name",
            "standard",
            "assignee",
            "assignee_name",
            "done",
            "done_at",
            "result_name",
            "added",
            "reason",
        ]
        read_only_fields = fields

    def get_name(self, obj: SampleTest) -> str:
        return rules.label_of(obj.key)

    def get_standard(self, obj: SampleTest) -> str:
        found = rules.TESTDEF.get(obj.key)
        return found.standard if found else ""

    def get_assignee_name(self, obj: SampleTest) -> str:
        return _name(obj.assignee)

    def get_result_name(self, obj: SampleTest) -> str:
        return obj.result_file.name if obj.result_file else ""


class SampleExtraSerializer(serializers.ModelSerializer[ExtraTestRequest]):
    name = serializers.SerializerMethodField()
    requested_by_name = serializers.SerializerMethodField()

    class Meta:
        model = ExtraTestRequest
        fields = [
            "id",
            "key",
            "name",
            "reason",
            "state",
            "requested_by_name",
            "requested_at",
        ]
        read_only_fields = fields

    def get_name(self, obj: ExtraTestRequest) -> str:
        return rules.label_of(obj.key)

    def get_requested_by_name(self, obj: ExtraTestRequest) -> str:
        return _name(obj.requested_by)


class SamplePhotoSerializer(serializers.ModelSerializer[SamplePhoto]):
    class Meta:
        model = SamplePhoto
        fields = ["id", "created_at"]
        read_only_fields = fields


class SampleDetailSerializer(SampleSerializer):
    tests = SampleTestSerializer(many=True, read_only=True)
    extra_requests = SampleExtraSerializer(many=True, read_only=True)
    photos = SamplePhotoSerializer(many=True, read_only=True)
    received_by_name = serializers.SerializerMethodField()
    issued_by_name = serializers.SerializerMethodField()
    created_by_name = serializers.SerializerMethodField()
    department = serializers.SerializerMethodField()
    dispose_on = serializers.SerializerMethodField()
    can_approve = serializers.SerializerMethodField()
    extra_choices = serializers.SerializerMethodField()

    class Meta(SampleSerializer.Meta):
        fields = [
            *SampleSerializer.Meta.fields,
            "project",
            "material",
            "material_source",
            "delivery",
            "sent_by",
            "quantity",
            "sampled_by",
            "sampled_at",
            "location",
            "transport",
            "phone",
            "request_no",
            "report_no",
            "origin",
            "origin_ref",
            "received_mode",
            "received_on",
            "received_by_name",
            "issued_at",
            "issued_by_name",
            "created_by_name",
            "department",
            "dispose_on",
            "can_approve",
            "extra_choices",
            "tests",
            "extra_requests",
            "photos",
        ]
        read_only_fields = fields

    def get_received_by_name(self, obj: Sample) -> str:
        return _name(obj.received_by)

    def get_issued_by_name(self, obj: Sample) -> str:
        return _name(obj.issued_by)

    def get_created_by_name(self, obj: Sample) -> str:
        return _name(obj.created_by)

    def get_department(self, obj: Sample) -> str:
        return rules.SAMPTYPE[obj.sample_type].department

    def get_dispose_on(self, obj: Sample) -> str:
        return services.dispose_on(obj)

    def get_can_approve(self, obj: Sample) -> bool:
        return bool(self.context.get("approve"))

    def get_extra_choices(self, obj: Sample) -> list[str]:
        have = {t.key for t in obj.tests.all()}
        return [k for k in rules.allowed_tests(obj.sample_type) if k not in have]


class SampleCreateSerializer(serializers.Serializer[Any]):
    sample_type = serializers.ChoiceField(choices=SampleType.choices)
    customer = serializers.PrimaryKeyRelatedField(queryset=Customer.objects.all())
    project = serializers.PrimaryKeyRelatedField(
        queryset=Project.objects.all(), required=False, allow_null=True
    )
    tests = serializers.ListField(
        child=serializers.CharField(max_length=10), allow_empty=True
    )
    project_text = serializers.CharField(
        max_length=200, required=False, allow_blank=True
    )
    material = serializers.CharField(max_length=100, required=False, allow_blank=True)
    material_source = serializers.ChoiceField(
        choices=MaterialSource.choices, required=False
    )
    delivery = serializers.ChoiceField(choices=Delivery.choices, required=False)
    sent_by = serializers.ChoiceField(
        choices=SentBy.choices, required=False, allow_blank=True
    )
    quantity = serializers.CharField(max_length=50, required=False, allow_blank=True)
    sampled_by = serializers.CharField(max_length=200, required=False, allow_blank=True)
    sampled_at = serializers.DateTimeField(required=False, allow_null=True)
    location = serializers.CharField(max_length=200, required=False, allow_blank=True)
    transport = serializers.CharField(max_length=100, required=False, allow_blank=True)
    phone = serializers.CharField(max_length=32, required=False, allow_blank=True)
    pay_status = serializers.ChoiceField(choices=PayStatus.choices, required=False)
    is_trial = serializers.BooleanField(required=False, default=False)


class SampleReceiveSerializer(serializers.Serializer[Any]):
    mode = serializers.ChoiceField(choices=ReceivedMode.choices)
    photos = serializers.PrimaryKeyRelatedField(
        queryset=StoredFile.objects.all(), many=True
    )


class SampleAssignSerializer(serializers.Serializer[Any]):
    assignee = serializers.IntegerField()


class SampleResultSerializer(serializers.Serializer[Any]):
    file = serializers.PrimaryKeyRelatedField(queryset=StoredFile.objects.all())


class SampleExtraWriteSerializer(serializers.Serializer[Any]):
    key = serializers.CharField(max_length=10)
    reason = serializers.CharField(max_length=300)


class SampleDecideSerializer(serializers.Serializer[Any]):
    approve = serializers.BooleanField()


class SampleTestDefSerializer(serializers.Serializer[Any]):
    key = serializers.CharField()
    name = serializers.CharField()
    standard = serializers.CharField()


class SampleTypeDefSerializer(serializers.Serializer[Any]):
    key = serializers.CharField()
    title = serializers.CharField()
    prefix = serializers.CharField()
    default = serializers.ListField(child=serializers.CharField())
    optional = serializers.ListField(child=serializers.CharField())


class SampleCatalogueSerializer(serializers.Serializer[Any]):
    tests = SampleTestDefSerializer(many=True)
    types = SampleTypeDefSerializer(many=True)


class SampleTesterSerializer(serializers.Serializer[Any]):
    id = serializers.IntegerField()
    name = serializers.CharField()
