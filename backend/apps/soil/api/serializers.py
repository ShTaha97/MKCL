"""Shapes of the soil API. Rules live in the services."""

from typing import Any

from django.db.models import Q, QuerySet
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.accounts.models import User
from apps.ai import service as ai
from apps.core.models import StoredFile
from apps.core.text import search_key, to_latin_digits
from apps.master.models import Customer, EngineeringOffice

from .. import dispatch, field, geo, reports, services, workflow
from ..models import (
    Borehole,
    BoreholeLog,
    DispatchChange,
    DispatchDay,
    Lane,
    Layer,
    LogStatus,
    PartyType,
    PayStatus,
    PhotoSlot,
    Priority,
    ProjectLog,
    Recommendations,
    Rig,
    SitePhoto,
    SoilProject,
    SoilReport,
    Stage,
    StageEvent,
    Stop,
)
from .office_serializers import SoilRecommendationsSerializer, SoilReportSerializer
from .parts import SoilMissingSerializer, SoilSptSerializer

MONEY_FIELDS = ("price", "pay_status", "pay_exception")


def _name(user: User | None) -> str:
    if user is None:
        return ""
    return user.display_name or user.username


class SoilPersonSerializer(serializers.ModelSerializer[User]):
    name = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ["id", "name"]

    def get_name(self, user: User) -> str:
        return _name(user)


class SoilNewCustomerSerializer(serializers.Serializer[Any]):
    kind = serializers.ChoiceField(choices=Customer.Kind.choices)
    name = serializers.CharField(max_length=200)
    mobile = serializers.CharField(max_length=32, required=False, allow_blank=True)
    id_number = serializers.CharField(max_length=32, required=False, allow_blank=True)


class SoilProjectWriteSerializer(serializers.Serializer[Any]):
    """The «اتفاق» form; also the inbox conversion."""

    customer = serializers.PrimaryKeyRelatedField(
        queryset=Customer.objects.all(), required=False, allow_null=True
    )
    new_customer = SoilNewCustomerSerializer(required=False)
    office = serializers.PrimaryKeyRelatedField(
        queryset=EngineeringOffice.objects.all(), required=False, allow_null=True
    )
    party_type = serializers.ChoiceField(choices=PartyType.choices, required=False)
    party_name = serializers.CharField(max_length=200, required=False, allow_blank=True)
    agreed_by = serializers.CharField(max_length=150, required=False, allow_blank=True)
    building_type = serializers.CharField(
        max_length=100, required=False, allow_blank=True
    )
    floors = serializers.CharField(max_length=100, required=False, allow_blank=True)
    city = serializers.CharField(max_length=100, required=False, allow_blank=True)
    district = serializers.CharField(max_length=100, required=False, allow_blank=True)
    plan = serializers.CharField(max_length=100, required=False, allow_blank=True)
    plot_number = serializers.CharField(max_length=50, required=False, allow_blank=True)
    boreholes = serializers.IntegerField(min_value=1, max_value=50, required=False)
    borehole_plan = serializers.CharField(
        max_length=500, required=False, allow_blank=True
    )
    priority = serializers.ChoiceField(choices=Priority.choices, required=False)
    is_big = serializers.BooleanField(required=False)
    price = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=0, required=False, allow_null=True
    )
    pay_status = serializers.ChoiceField(choices=PayStatus.choices, required=False)
    pay_exception = serializers.CharField(
        max_length=300, required=False, allow_blank=True
    )
    client_attends = serializers.BooleanField(required=False)
    consultant_attends = serializers.BooleanField(required=False)
    consultant_number = serializers.CharField(
        max_length=50, required=False, allow_blank=True
    )
    bentonite = serializers.BooleanField(required=False)
    engineer_attends = serializers.BooleanField(required=False)
    notes = serializers.CharField(max_length=1000, required=False, allow_blank=True)
    opened_on = serializers.DateField(required=False)
    location = serializers.CharField(max_length=2000, required=False, allow_blank=True)
    lat = serializers.DecimalField(
        max_digits=9, decimal_places=6, required=False, allow_null=True
    )
    lng = serializers.DecimalField(
        max_digits=9, decimal_places=6, required=False, allow_null=True
    )
    deed_file = serializers.PrimaryKeyRelatedField(
        queryset=StoredFile.objects.all(), required=False, allow_null=True
    )
    is_trial = serializers.BooleanField(required=False)


class SoilProjectUpdateSerializer(serializers.Serializer[Any]):
    office = serializers.PrimaryKeyRelatedField(
        queryset=EngineeringOffice.objects.all(), required=False, allow_null=True
    )
    party_type = serializers.ChoiceField(choices=PartyType.choices, required=False)
    party_name = serializers.CharField(max_length=200, required=False, allow_blank=True)
    agreed_by = serializers.CharField(max_length=150, required=False, allow_blank=True)
    building_type = serializers.CharField(
        max_length=100, required=False, allow_blank=True
    )
    floors = serializers.CharField(max_length=100, required=False, allow_blank=True)
    district = serializers.CharField(max_length=100, required=False, allow_blank=True)
    plan = serializers.CharField(max_length=100, required=False, allow_blank=True)
    plot_number = serializers.CharField(max_length=50, required=False, allow_blank=True)
    boreholes = serializers.IntegerField(min_value=1, max_value=50, required=False)
    borehole_plan = serializers.CharField(
        max_length=500, required=False, allow_blank=True
    )
    priority = serializers.ChoiceField(choices=Priority.choices, required=False)
    is_big = serializers.BooleanField(required=False)
    price = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=0, required=False, allow_null=True
    )
    pay_status = serializers.ChoiceField(choices=PayStatus.choices, required=False)
    pay_exception = serializers.CharField(
        max_length=300, required=False, allow_blank=True
    )
    client_attends = serializers.BooleanField(required=False)
    consultant_attends = serializers.BooleanField(required=False)
    consultant_number = serializers.CharField(
        max_length=50, required=False, allow_blank=True
    )
    bentonite = serializers.BooleanField(required=False)
    engineer_attends = serializers.BooleanField(required=False)
    notes = serializers.CharField(max_length=1000, required=False, allow_blank=True)


class SoilProjectFilterSerializer(serializers.Serializer[Any]):
    stage = serializers.IntegerField(min_value=1, max_value=10, required=False)
    q = serializers.CharField(max_length=100, required=False, allow_blank=True)


class SoilStageMoveSerializer(serializers.Serializer[Any]):
    to = serializers.ChoiceField(choices=Stage.choices)
    note = serializers.CharField(max_length=500, required=False, allow_blank=True)
    expected = serializers.ChoiceField(choices=Stage.choices, required=False)


class SoilLocationSerializer(serializers.Serializer[Any]):
    location = serializers.CharField(max_length=2000, required=False, allow_blank=True)
    lat = serializers.FloatField(required=False, allow_null=True)
    lng = serializers.FloatField(required=False, allow_null=True)
    easting = serializers.FloatField(required=False, allow_null=True)
    northing = serializers.FloatField(required=False, allow_null=True)


class SoilPointSerializer(serializers.Serializer[Any]):
    lat = serializers.FloatField()
    lng = serializers.FloatField()
    approximate = serializers.BooleanField()
    easting = serializers.FloatField()
    northing = serializers.FloatField()


class SoilFileSerializer(serializers.Serializer[Any]):
    file = serializers.PrimaryKeyRelatedField(queryset=StoredFile.objects.all())


class SoilDeedConfirmSerializer(serializers.Serializer[Any]):
    values = serializers.DictField(child=serializers.CharField(allow_blank=True))

    def validate_values(self, value: dict[str, str]) -> dict[str, str]:
        unknown = set(value) - set(ai.DEED_FIELDS)
        if unknown:
            raise serializers.ValidationError(
                f"Unknown deed fields: {', '.join(sorted(unknown))}"
            )
        return value


class SoilReasonSerializer(serializers.Serializer[Any]):
    reason = serializers.CharField(max_length=300)


class SoilNoteSerializer(serializers.Serializer[Any]):
    note = serializers.CharField(max_length=300, required=False, allow_blank=True)


class SoilStageEventSerializer(serializers.ModelSerializer[StageEvent]):
    actor_name = serializers.SerializerMethodField()

    class Meta:
        model = StageEvent
        fields = ["from_stage", "to_stage", "action", "note", "actor_name", "at"]

    def get_actor_name(self, event: StageEvent) -> str:
        return _name(event.actor)


class SoilProjectLogSerializer(serializers.ModelSerializer[ProjectLog]):
    class Meta:
        model = ProjectLog
        fields = ["level", "text", "at"]


class SoilPlotBriefSerializer(serializers.Serializer[Any]):
    id = serializers.IntegerField()
    key = serializers.CharField()
    city = serializers.CharField()
    approved = serializers.SerializerMethodField()
    approved_at = serializers.DateTimeField()

    def get_approved(self, plot: Any) -> bool:
        return plot.approved_at is not None


class SoilMoveSerializer(serializers.Serializer[Any]):
    to = serializers.IntegerField()
    action = serializers.CharField()
    needs_note = serializers.BooleanField()


class SoilStampSerializer(serializers.Serializer[Any]):
    stage = serializers.IntegerField()
    by = serializers.CharField()
    at = serializers.DateTimeField()


class SoilProjectSerializer(serializers.ModelSerializer[SoilProject]):
    """A project row. Money is shown only to holders of `lab.money.view`."""

    customer_name = serializers.CharField(source="customer.name", read_only=True)
    customer_mobile = serializers.CharField(source="customer.mobile", read_only=True)
    stage_label = serializers.CharField(source="get_stage_display", read_only=True)
    plot_info = SoilPlotBriefSerializer(source="plot", read_only=True, allow_null=True)
    utm = serializers.SerializerMethodField()

    class Meta:
        model = SoilProject
        fields = [
            "id",
            "mg",
            "stage",
            "stage_label",
            "delivered_at",
            "opened_on",
            "customer",
            "customer_name",
            "customer_mobile",
            "project",
            "plot",
            "plot_info",
            "office",
            "inbox_item",
            "party_type",
            "party_name",
            "agreed_by",
            "building_type",
            "floors",
            "city",
            "district",
            "plan",
            "plot_number",
            "boreholes",
            "borehole_plan",
            "priority",
            "is_big",
            "price",
            "pay_status",
            "pay_exception",
            "client_attends",
            "consultant_attends",
            "consultant_number",
            "bentonite",
            "engineer_attends",
            "notes",
            "lat",
            "lng",
            "location_approximate",
            "utm",
            "is_trial",
            "created_at",
        ]

    def get_utm(self, project: SoilProject) -> list[float] | None:
        found = services.utm_of(project)
        return [round(found[0], 2), round(found[1], 2)] if found else None

    def to_representation(self, instance: SoilProject) -> dict[str, Any]:
        data = dict(super().to_representation(instance))
        if not self.context.get("money", False):
            for name in MONEY_FIELDS:
                data[name] = None
        return data


class SoilProjectDetailSerializer(SoilProjectSerializer):
    deed_file = serializers.UUIDField(source="deed_file_id", read_only=True)
    deed_reading = serializers.JSONField(read_only=True)
    deed_confirmed = serializers.JSONField(read_only=True)
    deed_confirmed_at = serializers.DateTimeField(read_only=True)
    events = SoilStageEventSerializer(source="stage_events", many=True, read_only=True)
    log_lines = SoilProjectLogSerializer(many=True, read_only=True)
    moves = serializers.SerializerMethodField()
    stamps = serializers.SerializerMethodField()
    has_log = serializers.SerializerMethodField()
    log_id = serializers.SerializerMethodField()
    log_status = serializers.SerializerMethodField()
    recommendations = serializers.SerializerMethodField()
    report = serializers.SerializerMethodField()
    calculation_ready = serializers.SerializerMethodField()

    class Meta(SoilProjectSerializer.Meta):
        fields = [
            *SoilProjectSerializer.Meta.fields,
            "deed_file",
            "deed_reading",
            "deed_confirmed",
            "deed_confirmed_at",
            "events",
            "log_lines",
            "moves",
            "stamps",
            "has_log",
            "log_id",
            "log_status",
            "recommendations",
            "report",
            "calculation_ready",
        ]

    def get_moves(self, project: SoilProject) -> list[dict[str, Any]]:
        user = self.context.get("user")
        if user is None:
            return []
        rows = workflow.allowed_moves(user, project)
        return list(SoilMoveSerializer(rows, many=True).data)

    def get_stamps(self, project: SoilProject) -> list[dict[str, Any]]:
        """Who did each stage: final approvers only (spec §6)."""
        if not self.context.get("final", False):
            return []
        rows = [
            {"stage": stage, **value}
            for stage, value in sorted(workflow.stamps(project).items())
        ]
        return list(SoilStampSerializer(rows, many=True).data)

    def _log(self, project: SoilProject) -> BoreholeLog | None:
        """The driller's log, if one was opened (D-138 a)."""
        try:
            return project.borehole_log
        except BoreholeLog.DoesNotExist:
            return None

    def get_has_log(self, project: SoilProject) -> bool:
        return self._log(project) is not None

    def get_log_id(self, project: SoilProject) -> int | None:
        log = self._log(project)
        return log.pk if log else None

    @extend_schema_field(
        serializers.ChoiceField(choices=LogStatus.choices, allow_null=True)
    )
    def get_log_status(self, project: SoilProject) -> str | None:
        """work, hold or review; None before the driller arrives."""
        log = self._log(project)
        return log.status if log else None

    @extend_schema_field(SoilRecommendationsSerializer(allow_null=True))
    def get_recommendations(self, project: SoilProject) -> dict[str, Any] | None:
        """The engineer's recommendations, from the log approval on (P7)."""
        found = Recommendations.objects.filter(soil_project=project).first()
        return dict(SoilRecommendationsSerializer(found).data) if found else None

    @extend_schema_field(SoilReportSerializer(allow_null=True))
    def get_report(self, project: SoilProject) -> dict[str, Any] | None:
        """Writer, versions, review and issue, once a writer is assigned (P7)."""
        found = (
            SoilReport.objects.select_related(
                "writer", "current_version", "served_version"
            )
            .filter(soil_project=project)
            .first()
        )
        if found is None:
            return None
        data = dict(SoilReportSerializer(found).data)
        if not self.context.get("money", False):
            data["unpaid_reason"] = ""
        return data

    def get_calculation_ready(self, project: SoilProject) -> bool:
        """The writer can be assigned (D-139 #2): a computed footing or an
        uploaded file; rock needs the file."""
        return reports.calculation_ready(project)


class SoilConvertSerializer(SoilProjectWriteSerializer):
    pass


# Dispatch ---------------------------------------------------------------------


class SoilRigSerializer(serializers.ModelSerializer[Rig]):
    driller = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(is_active=True), required=False, allow_null=True
    )
    driller_name = serializers.SerializerMethodField()

    class Meta:
        model = Rig
        fields = ["id", "name", "order", "is_active", "driller", "driller_name"]

    def get_driller_name(self, rig: Rig) -> str:
        return _name(rig.driller)


class SoilStopSerializer(serializers.ModelSerializer[Stop]):
    code = serializers.CharField(read_only=True)
    client = serializers.CharField(read_only=True)
    mg = serializers.SerializerMethodField()
    plot_approved = serializers.SerializerMethodField()
    engineer_name = serializers.SerializerMethodField()

    class Meta:
        model = Stop
        fields = [
            "id",
            "lane",
            "position",
            "soil_project",
            "mg",
            "code",
            "client",
            "district",
            "priority",
            "note",
            "time",
            "tag",
            "engineer",
            "engineer_name",
            "engineer_check",
            "merged_with_previous",
            "total_boreholes",
            "total_cores",
            "wait_reason",
            "state",
            "problem",
            "plot_approved",
        ]

    def get_mg(self, stop: Stop) -> str:
        return stop.soil_project.mg if stop.soil_project else ""

    def get_plot_approved(self, stop: Stop) -> bool | None:
        """None: no plot to approve (temporary stop, or no plot yet)."""
        project = stop.soil_project
        if project is None or project.plot is None:
            return None
        return project.plot.approved_at is not None

    def get_engineer_name(self, stop: Stop) -> str:
        return _name(stop.engineer)


class SoilLaneSerializer(serializers.ModelSerializer[Lane]):
    rig = SoilRigSerializer(read_only=True)
    stops = serializers.SerializerMethodField()

    class Meta:
        model = Lane
        fields = ["id", "rig", "is_off", "stops"]

    def get_stops(self, lane: Lane) -> list[dict[str, Any]]:
        stops = lane.stops.select_related(
            "soil_project__customer", "soil_project__plot", "engineer"
        ).order_by("position", "pk")
        return list(SoilStopSerializer(stops, many=True).data)


class SoilChangeSerializer(serializers.ModelSerializer[DispatchChange]):
    actor_name = serializers.SerializerMethodField()

    class Meta:
        model = DispatchChange
        fields = ["text", "actor_name", "at"]

    def get_actor_name(self, change: DispatchChange) -> str:
        return _name(change.actor)


class SoilUnpaidSerializer(serializers.Serializer[Any]):
    id = serializers.IntegerField()
    mg = serializers.CharField()
    customer_name = serializers.CharField(source="customer.name")


class SoilBoardSerializer(serializers.ModelSerializer[DispatchDay]):
    lanes = serializers.SerializerMethodField()
    waiting = serializers.SerializerMethodField()
    waiting_payment = serializers.SerializerMethodField()
    unapproved_plots = serializers.SerializerMethodField()
    changes = serializers.SerializerMethodField()
    approved_by_name = serializers.SerializerMethodField()

    class Meta:
        model = DispatchDay
        fields = [
            "id",
            "day",
            "approved_at",
            "approved_by_name",
            "lanes",
            "waiting",
            "waiting_payment",
            "unapproved_plots",
            "changes",
        ]

    def get_lanes(self, day: DispatchDay) -> list[dict[str, Any]]:
        lanes = day.lanes.select_related("rig", "rig__driller").order_by(
            "rig__order", "rig_id"
        )
        return list(SoilLaneSerializer(lanes, many=True).data)

    def get_waiting(self, day: DispatchDay) -> list[dict[str, Any]]:
        return list(SoilStopSerializer(dispatch.waiting_list(), many=True).data)

    def get_waiting_payment(self, day: DispatchDay) -> list[dict[str, Any]]:
        return list(SoilUnpaidSerializer(services.unpaid_waiting(), many=True).data)

    def get_unapproved_plots(self, day: DispatchDay) -> list[str]:
        return dispatch.unapproved_plots(day)

    def get_changes(self, day: DispatchDay) -> list[dict[str, Any]]:
        changes = DispatchChange.objects.filter(day=day).select_related("actor")[:40]
        return list(SoilChangeSerializer(changes, many=True).data)

    def get_approved_by_name(self, day: DispatchDay) -> str:
        return _name(day.approved_by)


class SoilAddStopSerializer(serializers.Serializer[Any]):
    soil_project = serializers.PrimaryKeyRelatedField(
        queryset=SoilProject.objects.all(), required=False, allow_null=True
    )
    temp_name = serializers.CharField(max_length=200, required=False, allow_blank=True)
    district = serializers.CharField(max_length=100, required=False, allow_blank=True)
    time = serializers.CharField(max_length=20, required=False, allow_blank=True)
    note = serializers.CharField(max_length=300, required=False, allow_blank=True)


class SoilStopUpdateSerializer(serializers.Serializer[Any]):
    time = serializers.CharField(max_length=20, required=False, allow_blank=True)
    note = serializers.CharField(max_length=500, required=False, allow_blank=True)
    priority = serializers.ChoiceField(choices=Priority.choices, required=False)
    engineer = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(is_active=True), required=False, allow_null=True
    )
    engineer_check = serializers.CharField(
        max_length=300, required=False, allow_blank=True
    )
    merged_with_previous = serializers.BooleanField(required=False)
    total_boreholes = serializers.IntegerField(
        min_value=0, max_value=500, required=False, allow_null=True
    )
    total_cores = serializers.IntegerField(
        min_value=0, max_value=500, required=False, allow_null=True
    )


class SoilMoveStopSerializer(serializers.Serializer[Any]):
    lane = serializers.PrimaryKeyRelatedField(queryset=Lane.objects.all())
    position = serializers.IntegerField(min_value=0, required=False, allow_null=True)


class SoilSwapSerializer(serializers.Serializer[Any]):
    soil_project = serializers.PrimaryKeyRelatedField(
        queryset=SoilProject.objects.all()
    )
    reason = serializers.CharField(max_length=300)


class SoilPlaceSerializer(serializers.Serializer[Any]):
    lane = serializers.PrimaryKeyRelatedField(queryset=Lane.objects.all())


class SoilLaneOffSerializer(serializers.Serializer[Any]):
    off = serializers.BooleanField()


# Field ------------------------------------------------------------------------


class SoilRouteStopSerializer(SoilStopSerializer):
    mobile = serializers.SerializerMethodField()
    lat = serializers.SerializerMethodField()
    lng = serializers.SerializerMethodField()
    navigation_url = serializers.SerializerMethodField()
    log_id = serializers.SerializerMethodField()

    class Meta(SoilStopSerializer.Meta):
        fields = [
            *SoilStopSerializer.Meta.fields,
            "mobile",
            "lat",
            "lng",
            "navigation_url",
            "log_id",
        ]

    def _point(self, stop: Stop) -> tuple[Any, Any] | None:
        project = stop.soil_project
        if project is None:
            return None
        if project.plot is not None and project.plot.lat is not None:
            return project.plot.lat, project.plot.lng
        if project.lat is not None:
            return project.lat, project.lng
        return None

    def get_mobile(self, stop: Stop) -> str:
        return stop.soil_project.customer.mobile if stop.soil_project else ""

    def get_lat(self, stop: Stop) -> str | None:
        point = self._point(stop)
        return str(point[0]) if point else None

    def get_lng(self, stop: Stop) -> str | None:
        point = self._point(stop)
        return str(point[1]) if point else None

    def get_navigation_url(self, stop: Stop) -> str:
        point = self._point(stop)
        if point is None:
            return ""
        return (
            "https://www.google.com/maps/dir/?api=1&destination="
            f"{point[0]},{point[1]}&travelmode=driving"
        )

    def get_log_id(self, stop: Stop) -> int | None:
        project = stop.soil_project
        if project is None:
            return None
        log = BoreholeLog.objects.filter(soil_project=project).first()
        return log.pk if log else None


class SoilRouteSerializer(serializers.Serializer[Any]):
    day = serializers.DateField()
    rig = SoilRigSerializer(allow_null=True)
    stops = SoilRouteStopSerializer(many=True)


class SoilRouteFilterSerializer(serializers.Serializer[Any]):
    date = serializers.DateField(required=False)
    rig = serializers.PrimaryKeyRelatedField(
        queryset=Rig.objects.all(), required=False, allow_null=True
    )


class SoilProblemSerializer(serializers.Serializer[Any]):
    reason = serializers.ChoiceField(choices=sorted(field.PROBLEMS.items()))
    note = serializers.CharField(max_length=200, required=False, allow_blank=True)


class SoilLayerSerializer(serializers.ModelSerializer[Layer]):
    class Meta:
        model = Layer
        fields = [
            "depth_from",
            "depth_to",
            "soil_type",
            "colour",
            "moisture",
            "boulders",
            "boulders_percent",
            "note",
            "rqd",
            "core_recovery",
        ]
        extra_kwargs: dict[str, dict[str, Any]] = {
            "depth_from": {"min_value": 0},
            "depth_to": {"min_value": 0},
        }


class SoilBoreholeSerializer(serializers.ModelSerializer[Borehole]):
    layers = SoilLayerSerializer(many=True, required=False)
    spt = SoilSptSerializer(many=True, required=False)
    easting = serializers.SerializerMethodField()
    northing = serializers.SerializerMethodField()

    class Meta:
        model = Borehole
        fields = [
            "name",
            "lat",
            "lng",
            "easting",
            "northing",
            "gps_accuracy",
            "gps_source",
            "outside_reason",
            "water_depth",
            "water_reference",
            "water_remeasure",
            "ground_level",
            "layers",
            "spt",
        ]
        extra_kwargs: dict[str, dict[str, Any]] = {"name": {"validators": []}}

    def _utm(self, hole: Borehole) -> tuple[float, float] | None:
        if hole.lat is None or hole.lng is None:
            return None
        return geo.to_utm(float(hole.lat), float(hole.lng))

    def get_easting(self, hole: Borehole) -> float | None:
        found = self._utm(hole)
        return round(found[0], 2) if found else None

    def get_northing(self, hole: Borehole) -> float | None:
        found = self._utm(hole)
        return round(found[1], 2) if found else None

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        lat, lng = attrs.get("lat"), attrs.get("lng")
        if (lat is None) != (lng is None):
            raise serializers.ValidationError({"lat": "Give both lat and lng."})
        if (
            lat is not None
            and lng is not None
            and not geo.inside_ksa(float(lat), float(lng))
        ):
            raise serializers.ValidationError(
                {"lat": serializers.ErrorDetail("Outside KSA.", code="outside_ksa")}
            )
        return attrs


class SoilBoreholesWriteSerializer(serializers.Serializer[Any]):
    boreholes = SoilBoreholeSerializer(many=True)


class SoilPhotoSerializer(serializers.ModelSerializer[SitePhoto]):
    class Meta:
        model = SitePhoto
        fields = ["id", "slot", "borehole_name", "file", "taken_at"]


class SoilPhotoWriteSerializer(serializers.Serializer[Any]):
    slot = serializers.ChoiceField(choices=PhotoSlot.choices)
    borehole = serializers.CharField(max_length=10, required=False, allow_blank=True)
    file = serializers.PrimaryKeyRelatedField(queryset=StoredFile.objects.all())


class SoilLogSerializer(serializers.ModelSerializer[BoreholeLog]):
    mg = serializers.CharField(source="soil_project.mg", read_only=True)
    customer_name = serializers.CharField(
        source="soil_project.customer.name", read_only=True
    )
    boreholes = SoilBoreholeSerializer(many=True, read_only=True)
    photos = SoilPhotoSerializer(many=True, read_only=True)
    missing = serializers.SerializerMethodField()

    class Meta:
        model = BoreholeLog
        fields = [
            "id",
            "soil_project",
            "mg",
            "customer_name",
            "status",
            "ground_level",
            "street_levels",
            "notes",
            "hold_reason",
            "hold_since",
            "arrived_at",
            "submitted_at",
            "boreholes",
            "photos",
            "missing",
        ]

    def get_missing(self, log: BoreholeLog) -> list[dict[str, Any]]:
        return list(SoilMissingSerializer(field.missing(log), many=True).data)


class SoilLogUpdateSerializer(serializers.Serializer[Any]):
    ground_level = serializers.CharField(
        max_length=100, required=False, allow_blank=True
    )
    street_levels = serializers.DictField(
        child=serializers.CharField(max_length=50, allow_blank=True), required=False
    )
    notes = serializers.CharField(max_length=1000, required=False, allow_blank=True)


def projects_for_search(
    projects: QuerySet[SoilProject], query: str
) -> QuerySet[SoilProject]:
    text = to_latin_digits(query.strip())
    if not text:
        return projects
    return projects.filter(
        Q(mg__icontains=text)
        | Q(customer__name_key__contains=search_key(text))
        | Q(district__icontains=text)
        | Q(plot_number__icontains=text)
    )
