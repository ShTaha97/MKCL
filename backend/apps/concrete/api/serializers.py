"""The concrete API's shapes (Phase 11)."""

from typing import Any

from django.urls import reverse
from django.utils import timezone
from rest_framework import serializers

from apps.core.models import StoredFile
from apps.master.models import Customer, Project

from .. import rules, services
from ..models import (
    AgeReport,
    Path,
    Pour,
    PourLoad,
    PourPhoto,
    Shape,
    Specimen,
    State,
)


def _name(user: Any) -> str:
    return services.who(user) if user is not None else ""


class PourSerializer(serializers.ModelSerializer[Pour]):
    """A row of the pours list."""

    state_label = serializers.CharField(source="get_state_display", read_only=True)
    customer_name = serializers.CharField(source="customer.name", read_only=True)
    customer_code = serializers.CharField(source="customer.code", read_only=True)

    class Meta:
        model = Pour
        fields: tuple[str, ...] = (
            "id",
            "ref",
            "state",
            "state_label",
            "is_trial",
            "customer",
            "customer_name",
            "customer_code",
            "project_text",
            "pour_location",
            "strength",
            "appointment",
            "approved_appointment",
            "code",
            "cast_date",
            "created_at",
        )
        read_only_fields: tuple[str, ...] = fields


class ConcreteLoadSerializer(serializers.ModelSerializer[PourLoad]):
    class Meta:
        model = PourLoad
        fields = services.LOAD_FIELDS


class ConcretePhotoSerializer(serializers.ModelSerializer[PourPhoto]):
    url = serializers.SerializerMethodField()

    class Meta:
        model = PourPhoto
        fields = ("id", "stage", "age", "specimen", "url", "taken_at")
        read_only_fields = fields

    def get_url(self, photo: PourPhoto) -> str:
        return reverse("concrete-photo", args=[photo.pour_id, photo.pk])


class ConcreteSpecimenSerializer(serializers.ModelSerializer[Specimen]):
    crushed_by_name = serializers.SerializerMethodField()

    class Meta:
        model = Specimen
        fields = (
            "id",
            "index",
            "sid",
            "code",
            "age",
            "crush_date",
            "in_tank",
            "extracted",
            "crushed",
            "weight",
            "diameter",
            "length",
            "load",
            "fracture",
            "area",
            "density",
            "mpa",
            "kgf",
            "crushed_at",
            "crushed_by_name",
        )
        read_only_fields = fields

    def get_crushed_by_name(self, specimen: Specimen) -> str:
        return _name(specimen.crushed_by)


class ConcreteAgeSerializer(serializers.ModelSerializer[AgeReport]):
    due = serializers.SerializerMethodField()
    overdue = serializers.SerializerMethodField()
    early_by_name = serializers.SerializerMethodField()

    class Meta:
        model = AgeReport
        fields = (
            "age",
            "crush_date",
            "status",
            "note",
            "early_reason",
            "early_at",
            "early_by_name",
            "extracted_at",
            "number",
            "due",
            "overdue",
        )
        read_only_fields = fields

    def get_due(self, report: AgeReport) -> bool:
        return services.is_due(report)

    def get_overdue(self, report: AgeReport) -> bool:
        return rules.is_overdue(report.crush_date, timezone.localdate())

    def get_early_by_name(self, report: AgeReport) -> str:
        return _name(report.early_by)


class PourDetailSerializer(PourSerializer):
    pour_tech_name = serializers.SerializerMethodField()
    receiver_name = serializers.SerializerMethodField()
    cylinders = serializers.SerializerMethodField()
    loads = ConcreteLoadSerializer(many=True, read_only=True)
    photos = ConcretePhotoSerializer(many=True, read_only=True)
    specimens = ConcreteSpecimenSerializer(many=True, read_only=True)
    reports = ConcreteAgeSerializer(many=True, read_only=True)

    class Meta(PourSerializer.Meta):
        fields = (
            *PourSerializer.Meta.fields,
            "project",
            "consultant",
            "address",
            "sta",
            "cement_type",
            "cement_content",
            "batching_plant",
            "shape",
            "pour_tech",
            "pour_tech_name",
            "planned_count",
            "executed_at",
            "receiver",
            "receiver_name",
            "received_at",
            "path",
            "received_count",
            "coded_at",
            "nc_reason",
            "nc_at",
            "nc_fix",
            "nc_fixed_at",
            "tank_at",
            "issued_at",
            "cylinders",
            "loads",
            "photos",
            "specimens",
            "reports",
        )
        read_only_fields = fields

    def get_pour_tech_name(self, pour: Pour) -> str:
        return _name(pour.pour_tech)

    def get_receiver_name(self, pour: Pour) -> str:
        return _name(pour.receiver)

    def get_cylinders(self, pour: Pour) -> int:
        return services.cylinders_of(pour)


class PourFilterSerializer(serializers.Serializer[Any]):
    q = serializers.CharField(required=False, allow_blank=True)
    state = serializers.ChoiceField(choices=State.choices, required=False)
    is_trial = serializers.BooleanField(required=False, allow_null=True, default=None)


class PourCreateSerializer(serializers.Serializer[Any]):
    customer = serializers.PrimaryKeyRelatedField(queryset=Customer.objects.all())
    project = serializers.PrimaryKeyRelatedField(
        queryset=Project.objects.all(), required=False, allow_null=True
    )
    project_text = serializers.CharField(
        required=False, allow_blank=True, max_length=200
    )
    consultant = serializers.CharField(required=False, allow_blank=True, max_length=200)
    address = serializers.CharField(required=False, allow_blank=True, max_length=300)
    pour_location = serializers.CharField(
        required=False, allow_blank=True, max_length=200
    )
    sta = serializers.CharField(required=False, allow_blank=True, max_length=50)
    cement_type = serializers.CharField(required=False, allow_blank=True, max_length=20)
    strength = serializers.CharField(required=False, allow_blank=True, max_length=30)
    cement_content = serializers.CharField(
        required=False, allow_blank=True, max_length=30
    )
    batching_plant = serializers.CharField(
        required=False, allow_blank=True, max_length=200
    )
    appointment = serializers.DateTimeField(required=False, allow_null=True)
    shape = serializers.ChoiceField(choices=Shape.choices, required=False)
    is_trial = serializers.BooleanField(default=False)


_PHOTOS = serializers.PrimaryKeyRelatedField(queryset=StoredFile.objects.all())


class ConcretePhotosSerializer(serializers.Serializer[Any]):
    photos = serializers.ListField(child=_PHOTOS, max_length=10)


class ConcreteDistributeSerializer(serializers.Serializer[Any]):
    technician = serializers.IntegerField()
    approved_appointment = serializers.DateTimeField(required=False, allow_null=True)
    planned_count = serializers.IntegerField(default=6)


class ConcreteExecuteSerializer(ConcretePhotosSerializer):
    loads = ConcreteLoadSerializer(many=True)


class ConcreteReceiverSerializer(serializers.Serializer[Any]):
    receiver = serializers.IntegerField()


class ConcreteCodeSerializer(ConcretePhotosSerializer):
    count = serializers.IntegerField(required=False, allow_null=True)
    path = serializers.ChoiceField(choices=Path.choices, default=Path.CURE_CRUSH)
    labels_match = serializers.BooleanField(default=False)
    intact = serializers.BooleanField(default=False)


class ConcreteReasonSerializer(serializers.Serializer[Any]):
    reason = serializers.CharField(max_length=500, allow_blank=True)


class ConcreteDecisionSerializer(serializers.Serializer[Any]):
    decision = serializers.CharField(max_length=500, allow_blank=True)


class ConcreteCrushPhotosSerializer(serializers.Serializer[Any]):
    machine = serializers.PrimaryKeyRelatedField(
        queryset=StoredFile.objects.all(), required=False, allow_null=True
    )
    weight = serializers.PrimaryKeyRelatedField(
        queryset=StoredFile.objects.all(), required=False, allow_null=True
    )
    size = serializers.PrimaryKeyRelatedField(
        queryset=StoredFile.objects.all(), required=False, allow_null=True
    )


class ConcreteResultRowSerializer(serializers.Serializer[Any]):
    sid = serializers.CharField(max_length=6)
    weight = serializers.CharField(required=False, allow_blank=True, max_length=12)
    diameter = serializers.CharField(required=False, allow_blank=True, max_length=12)
    length = serializers.CharField(required=False, allow_blank=True, max_length=12)
    load = serializers.CharField(required=False, allow_blank=True, max_length=12)
    fracture = serializers.IntegerField(required=False, allow_null=True)
    photos = ConcreteCrushPhotosSerializer(required=False)


class ConcreteResultsSerializer(serializers.Serializer[Any]):
    rows = ConcreteResultRowSerializer(many=True)


class ConcreteResultsAnswerSerializer(serializers.Serializer[Any]):
    missing = serializers.ListField(child=serializers.CharField())
    pour = PourDetailSerializer()


class ConcreteRoleSerializer(serializers.Serializer[Any]):
    role = serializers.ChoiceField(choices=("pour", "receive"))


class ConcretePersonSerializer(serializers.Serializer[Any]):
    id = serializers.IntegerField()
    name = serializers.CharField()


class ConcreteBoardItemSerializer(serializers.ModelSerializer[AgeReport]):
    pour = serializers.IntegerField(source="pour_id")
    ref = serializers.CharField(source="pour.ref")
    code = serializers.CharField(source="pour.code")
    customer_name = serializers.CharField(source="pour.customer.name")
    project_text = serializers.CharField(source="pour.project_text")
    is_trial = serializers.BooleanField(source="pour.is_trial")
    early = serializers.SerializerMethodField()
    overdue = serializers.SerializerMethodField()
    count = serializers.SerializerMethodField()
    crushed = serializers.SerializerMethodField()

    class Meta:
        model = AgeReport
        fields = (
            "pour",
            "ref",
            "code",
            "customer_name",
            "project_text",
            "is_trial",
            "age",
            "crush_date",
            "status",
            "early",
            "extracted_at",
            "overdue",
            "count",
            "crushed",
        )
        read_only_fields = fields

    def get_early(self, report: AgeReport) -> bool:
        return report.early_at is not None

    def get_overdue(self, report: AgeReport) -> bool:
        return rules.is_overdue(report.crush_date, timezone.localdate())

    def get_count(self, report: AgeReport) -> int:
        return report.pour.specimens.filter(age=report.age).count()

    def get_crushed(self, report: AgeReport) -> int:
        return report.pour.specimens.filter(age=report.age, crushed=True).count()


class ConcreteBoardSerializer(serializers.Serializer[Any]):
    due = ConcreteBoardItemSerializer(many=True)
    upcoming = ConcreteBoardItemSerializer(many=True)


class ConcreteReportSerializer(serializers.Serializer[Any]):
    """One age's C39 report (decision K2: the real receipt and crush dates)."""

    pour = PourDetailSerializer()
    report = ConcreteAgeSerializer()
    specimens = ConcreteSpecimenSerializer(many=True)
    spec_strength = serializers.DecimalField(
        max_digits=6, decimal_places=1, allow_null=True
    )
    avg_mpa = serializers.DecimalField(max_digits=6, decimal_places=1, allow_null=True)
    avg_kgf = serializers.DecimalField(max_digits=7, decimal_places=1, allow_null=True)
    slump = serializers.CharField()
    concrete_temp = serializers.CharField()
    cast_date = serializers.DateField(allow_null=True)
    received_date = serializers.DateField(allow_null=True)
    tested_date = serializers.DateField(allow_null=True)
    performed_by = serializers.CharField()
    checked_by = serializers.CharField()
    approver_name = serializers.CharField()
    approver_title = serializers.CharField()
