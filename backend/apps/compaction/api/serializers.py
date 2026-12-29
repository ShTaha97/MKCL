"""Shapes of the compaction API. Money is shown only with `lab.money.view`."""

from typing import Any

from rest_framework import serializers

from apps.core.models import StoredFile
from apps.master.models import Customer, Project

from .. import rules, services
from ..models import (
    CompactionContract,
    CompactionEvent,
    CompactionPoint,
    CompactionRequest,
    ContractType,
    Material,
    PayStatus,
    SampleType,
    Source,
    State,
    Template,
)

TABS = ("progress", "issued", "board", "final")
CONTRACT_MONEY = ("point_price", "value", "paid_amount", "total", "pay_label")


def _name(user: Any) -> str:
    return services.who(user) if user is not None else ""


class CompactionRequestFilterSerializer(serializers.Serializer[Any]):
    q = serializers.CharField(required=False, allow_blank=True)
    tab = serializers.ChoiceField(choices=[(t, t) for t in TABS], required=False)
    state = serializers.ChoiceField(choices=State.choices, required=False)
    contract = serializers.IntegerField(required=False)


class CompactionRequestSerializer(serializers.ModelSerializer[CompactionRequest]):
    """A request row."""

    state_label = serializers.CharField(source="get_state_display", read_only=True)
    template_label = serializers.CharField(
        source="get_template_display", read_only=True
    )
    customer_name = serializers.CharField(source="customer.name", read_only=True)
    customer_code = serializers.CharField(source="customer.code", read_only=True)
    technician_name = serializers.SerializerMethodField()
    contract_number = serializers.SerializerMethodField()
    pay_status = serializers.ChoiceField(
        choices=PayStatus.choices, read_only=True, allow_null=True
    )
    result = serializers.SerializerMethodField()

    class Meta:
        model = CompactionRequest
        fields = [
            "id",
            "number",
            "template",
            "template_label",
            "source",
            "customer",
            "customer_name",
            "customer_code",
            "project",
            "project_text",
            "address",
            "plot_number",
            "required",
            "urgent",
            "state",
            "state_label",
            "pay_status",
            "technician",
            "technician_name",
            "contract",
            "contract_number",
            "result",
            "return_reason",
            "is_trial",
            "created_at",
        ]
        read_only_fields = fields

    def get_technician_name(self, row: CompactionRequest) -> str:
        return _name(row.technician)

    def get_contract_number(self, row: CompactionRequest) -> str:
        return row.contract.number if row.contract else ""

    def get_result(self, row: CompactionRequest) -> str:
        return services.site_result(row)

    def to_representation(self, instance: CompactionRequest) -> dict[str, Any]:
        data = dict(super().to_representation(instance))
        if not self.context.get("money", False):
            data["pay_status"] = None
        return data


class CompactionPhotoSerializer(serializers.Serializer[Any]):
    id = serializers.IntegerField()


class CompactionPointSerializer(serializers.ModelSerializer[CompactionPoint]):
    dry = serializers.SerializerMethodField()
    pct = serializers.SerializerMethodField()
    passed = serializers.SerializerMethodField()
    photos = CompactionPhotoSerializer(many=True, read_only=True)

    class Meta:
        model = CompactionPoint
        fields = [
            "id",
            "order",
            "label",
            "wc",
            "wet",
            "note",
            "dry",
            "pct",
            "passed",
            "photos",
        ]
        read_only_fields = fields

    def _result(self, point: CompactionPoint) -> rules.PointResult:
        row = point.request
        return rules.point_result(point.wet, point.wc, row.mdd, row.required)

    def get_dry(self, point: CompactionPoint) -> str | None:
        dry = self._result(point).dry
        return None if dry is None else f"{rules.round3(dry):.3f}"

    def get_pct(self, point: CompactionPoint) -> str | None:
        pct = self._result(point).pct
        return None if pct is None else f"{rules.round1(pct):.1f}"

    def get_passed(self, point: CompactionPoint) -> bool | None:
        return self._result(point).passed


class CompactionEventSerializer(serializers.ModelSerializer[CompactionEvent]):
    actor_name = serializers.SerializerMethodField()

    class Meta:
        model = CompactionEvent
        fields = ["id", "text", "actor_name", "at"]
        read_only_fields = fields

    def get_actor_name(self, event: CompactionEvent) -> str:
        return services.who(event.actor)


class CompactionRequestDetailSerializer(CompactionRequestSerializer):
    points = CompactionPointSerializer(many=True, read_only=True)
    events = CompactionEventSerializer(many=True, read_only=True)
    missing = serializers.SerializerMethodField()
    result_label = serializers.SerializerMethodField()
    checked_by_name = serializers.SerializerMethodField()
    approved_by_name = serializers.SerializerMethodField()

    class Meta(CompactionRequestSerializer.Meta):
        fields = [
            *CompactionRequestSerializer.Meta.fields,
            "permit",
            "permit_no",
            "road_no",
            "road_len",
            "station",
            "road_width",
            "mdd",
            "omc",
            "layer_thk",
            "material",
            "surface",
            "test_location",
            "test_date",
            "note",
            "checked_by_name",
            "approved_by_name",
            "points",
            "events",
            "missing",
            "result_label",
        ]
        read_only_fields = fields

    def get_missing(self, row: CompactionRequest) -> list[str]:
        return services.missing(row)

    def get_result_label(self, row: CompactionRequest) -> str:
        return rules.RESULT_LABELS.get(services.site_result(row), "")

    def get_checked_by_name(self, row: CompactionRequest) -> str:
        return _name(row.checked_by)

    def get_approved_by_name(self, row: CompactionRequest) -> str:
        return _name(row.approved_by)


class CompactionRequestCreateSerializer(serializers.Serializer[Any]):
    template = serializers.ChoiceField(choices=Template.choices, default="general")
    customer = serializers.PrimaryKeyRelatedField(
        queryset=Customer.objects.all(), required=False, allow_null=True
    )
    project = serializers.PrimaryKeyRelatedField(
        queryset=Project.objects.all(), required=False, allow_null=True
    )
    contract = serializers.PrimaryKeyRelatedField(
        queryset=CompactionContract.objects.all(), required=False, allow_null=True
    )
    project_text = serializers.CharField(required=False, allow_blank=True)
    address = serializers.CharField(required=False, allow_blank=True)
    plot_number = serializers.CharField(required=False, allow_blank=True)
    permit = serializers.BooleanField(required=False, default=False)
    permit_no = serializers.CharField(required=False, allow_blank=True)
    road_no = serializers.CharField(required=False, allow_blank=True)
    road_len = serializers.CharField(required=False, allow_blank=True)
    station = serializers.CharField(required=False, allow_blank=True)
    road_width = serializers.CharField(required=False, allow_blank=True)
    urgent = serializers.BooleanField(required=False, default=False)
    note = serializers.CharField(required=False, allow_blank=True)
    is_trial = serializers.BooleanField(required=False, default=False)

    def get_fields(self) -> dict[str, serializers.Field[Any, Any, Any, Any]]:
        fields = super().get_fields()
        # Declared here: class attributes named so would hide Field attributes.
        fields["source"] = serializers.ChoiceField(
            choices=Source.choices, default="ext"
        )
        fields["required"] = serializers.ChoiceField(
            choices=[(n, str(n)) for n in rules.REQUIRED_CHOICES],
            default=rules.DEFAULT_REQUIRED,
        )
        return fields


class CompactionPaymentSerializer(serializers.Serializer[Any]):
    pay_status = serializers.ChoiceField(choices=PayStatus.choices)


class CompactionAssignSerializer(serializers.Serializer[Any]):
    technician = serializers.IntegerField()
    urgent = serializers.BooleanField(required=False, allow_null=True, default=None)


class CompactionPointWriteSerializer(serializers.Serializer[Any]):
    id = serializers.IntegerField()
    wc = serializers.DecimalField(
        max_digits=5, decimal_places=1, required=False, allow_null=True, min_value=0
    )
    wet = serializers.DecimalField(
        max_digits=6, decimal_places=3, required=False, allow_null=True, min_value=0
    )
    note = serializers.CharField(required=False, allow_blank=True, max_length=300)

    def get_fields(self) -> dict[str, serializers.Field[Any, Any, Any, Any]]:
        fields = super().get_fields()
        fields["label"] = serializers.CharField(
            required=False, allow_blank=True, max_length=100
        )
        return fields


class CompactionEntrySerializer(serializers.Serializer[Any]):
    mdd = serializers.DecimalField(
        max_digits=6, decimal_places=3, required=False, allow_null=True, min_value=0
    )
    omc = serializers.DecimalField(
        max_digits=5, decimal_places=1, required=False, allow_null=True, min_value=0
    )
    layer_thk = serializers.IntegerField(required=False, min_value=1, max_value=500)
    material = serializers.ChoiceField(choices=Material.choices, required=False)
    test_location = serializers.CharField(
        required=False, allow_blank=True, max_length=200
    )
    test_date = serializers.DateField(required=False, allow_null=True)
    points = CompactionPointWriteSerializer(many=True, required=False)


class CompactionPhotoWriteSerializer(serializers.Serializer[Any]):
    file = serializers.PrimaryKeyRelatedField(queryset=StoredFile.objects.all())


class CompactionReasonSerializer(serializers.Serializer[Any]):
    reason = serializers.CharField(allow_blank=True, max_length=500)


class CompactionTechnicianSerializer(serializers.Serializer[Any]):
    id = serializers.IntegerField()
    name = serializers.CharField()


class CompactionReportPointSerializer(serializers.Serializer[Any]):
    wc = serializers.CharField()
    wet = serializers.CharField()
    dry = serializers.CharField()
    mdd = serializers.CharField()
    pct = serializers.CharField()
    result = serializers.CharField()

    def get_fields(self) -> dict[str, serializers.Field[Any, Any, Any, Any]]:
        fields = super().get_fields()
        fields["label"] = serializers.CharField()
        fields["required"] = serializers.CharField()
        return fields


class CompactionReportSerializer(serializers.Serializer[Any]):
    number = serializers.CharField()
    template = serializers.ChoiceField(choices=Template.choices)
    customer_code = serializers.CharField()
    client_name = serializers.CharField()
    project = serializers.CharField()
    address = serializers.CharField()
    plot_number = serializers.CharField()
    permit_no = serializers.CharField()
    road_no = serializers.CharField()
    station = serializers.CharField()
    road_width = serializers.CharField()
    test_date = serializers.DateField(allow_null=True)
    test_location = serializers.CharField()
    layer_thk = serializers.IntegerField()
    material = serializers.CharField()
    surface = serializers.CharField()
    mdd = serializers.CharField()
    omc = serializers.CharField()
    result = serializers.CharField()
    result_label = serializers.CharField()
    tested_by = serializers.CharField()
    checked_by = serializers.CharField()
    approved_by = serializers.CharField()
    approved = serializers.BooleanField()
    is_trial = serializers.BooleanField()
    watermark = serializers.CharField()

    def get_fields(self) -> dict[str, serializers.Field[Any, Any, Any, Any]]:
        fields = super().get_fields()
        fields["required"] = serializers.IntegerField()
        fields["points"] = CompactionReportPointSerializer(many=True)
        return fields


# Contracts ----------------------------------------------------------------------------


class CompactionContractSerializer(serializers.ModelSerializer[CompactionContract]):
    ctype_label = serializers.CharField(source="get_ctype_display", read_only=True)
    customer_name = serializers.CharField(source="customer.name", read_only=True)
    total = serializers.DecimalField(
        max_digits=14, decimal_places=2, read_only=True, allow_null=True
    )
    pay_label = serializers.CharField(read_only=True, allow_null=True)
    # Hidden (null) without `lab.money.view`.
    paid_amount = serializers.DecimalField(
        max_digits=12, decimal_places=2, read_only=True, allow_null=True
    )
    receipt_number = serializers.SerializerMethodField()
    requests = serializers.SerializerMethodField()

    class Meta:
        model = CompactionContract
        fields = [
            "id",
            "number",
            "customer",
            "customer_name",
            "project",
            "project_text",
            "plot_number",
            "ctype",
            "ctype_label",
            "point_price",
            "points",
            "value",
            "trips",
            "paid_amount",
            "total",
            "pay_label",
            "includes_sample",
            "sample_type",
            "sample_id",
            "sample_code",
            "includes_level",
            "receipt",
            "receipt_number",
            "requests",
            "note",
            "is_trial",
            "created_at",
        ]
        read_only_fields = fields

    def get_receipt_number(self, contract: CompactionContract) -> str:
        return contract.receipt.letter_number if contract.receipt else ""

    def get_requests(self, contract: CompactionContract) -> int:
        return contract.requests.count()

    def to_representation(self, instance: CompactionContract) -> dict[str, Any]:
        data = dict(super().to_representation(instance))
        if not self.context.get("money", False):
            for name in CONTRACT_MONEY:
                data[name] = None
        return data


class CompactionContractCreateSerializer(serializers.Serializer[Any]):
    customer = serializers.PrimaryKeyRelatedField(queryset=Customer.objects.all())
    project = serializers.PrimaryKeyRelatedField(
        queryset=Project.objects.all(), required=False, allow_null=True
    )
    project_text = serializers.CharField(required=False, allow_blank=True)
    plot_number = serializers.CharField(required=False, allow_blank=True)
    ctype = serializers.ChoiceField(choices=ContractType.choices, default="point")
    point_price = serializers.DecimalField(
        max_digits=10, decimal_places=2, required=False, allow_null=True, min_value=0
    )
    points = serializers.IntegerField(required=False, min_value=0, default=0)
    value = serializers.DecimalField(
        max_digits=12, decimal_places=2, required=False, allow_null=True, min_value=0
    )
    trips = serializers.IntegerField(required=False, allow_null=True, min_value=0)
    paid_amount = serializers.DecimalField(
        max_digits=12, decimal_places=2, required=False, allow_null=True, min_value=0
    )
    includes_sample = serializers.BooleanField(required=False, default=False)
    sample_type = serializers.ChoiceField(
        choices=SampleType.choices, required=False, allow_blank=True
    )
    includes_level = serializers.BooleanField(required=False, default=False)
    note = serializers.CharField(required=False, allow_blank=True)
    is_trial = serializers.BooleanField(required=False, default=False)


class CompactionLinkReceiptSerializer(serializers.Serializer[Any]):
    receipt = serializers.IntegerField()
