"""Shapes of the soil office API (Phase 7). Rules live in `describe` and
`reports`."""

from decimal import Decimal
from typing import Any

from django.utils import timezone
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.accounts.models import User
from apps.barcode.services import verify_url
from apps.core.models import StoredFile
from apps.lab.services import RED_AFTER

from .. import describe, field, geo, reports, services
from ..models import (
    Base,
    Borehole,
    BoreholeLog,
    Layer,
    RecommendationEdit,
    Recommendations,
    SitePhoto,
    SoilProject,
    SoilReport,
    SoilReportVersion,
    SptReading,
    WorkingFile,
)
from .parts import SoilMissingSerializer, SoilSptSerializer


def _name(user: User | None) -> str:
    if user is None:
        return ""
    return user.display_name or user.username


def _range_terms(terms: tuple[str, ...]) -> list[str]:
    """«Loose», «Loose to medium dense», … (old rangeOpts)."""
    out: list[str] = []
    for index, term in enumerate(terms):
        out.append(term)
        if index < len(terms) - 1:
            out.append(f"{term} to {terms[index + 1].lower()}")
    return out


def _fracture_terms() -> list[str]:
    out: list[str] = []
    for index, term in enumerate(describe.FRACTURING):
        out.append(term)
        if index < len(describe.FRACTURING) - 1:
            out.append(describe.fracture_range(index, index + 1))
    return out


# Description ------------------------------------------------------------------


class SoilFractureHintSerializer(serializers.Serializer[Any]):
    value = serializers.CharField(allow_null=True)
    low = serializers.CharField()
    high = serializers.CharField()


class SoilDescribedLayerSerializer(serializers.ModelSerializer[Layer]):
    kind = serializers.SerializerMethodField()
    cohesive = serializers.SerializerMethodField()
    english = serializers.SerializerMethodField()
    n_values = serializers.SerializerMethodField()
    suggested_density = serializers.SerializerMethodField()
    suggested_fracturing = serializers.SerializerMethodField()

    class Meta:
        model = Layer
        fields = [
            "position",
            "depth_from",
            "depth_to",
            "soil_type",
            "driller_type",
            "kind",
            "cohesive",
            "colour",
            "moisture",
            "density",
            "weathering",
            "fracturing",
            "boulders",
            "boulders_percent",
            "note",
            "rqd",
            "core_recovery",
            "english",
            "n_values",
            "suggested_density",
            "suggested_fracturing",
        ]
        read_only_fields = fields

    def _readings(self) -> list[SptReading]:
        readings: list[SptReading] = self.context.get("readings", [])
        return readings

    def get_kind(self, layer: Layer) -> str:
        """none, other, fill, rock or soil."""
        return field.kind_of(layer.soil_type)

    def get_cohesive(self, layer: Layer) -> bool:
        return describe.is_cohesive(layer.soil_type)

    def get_english(self, layer: Layer) -> str:
        return describe.description_line(layer)

    def get_n_values(self, layer: Layer) -> list[int]:
        return describe.layer_n_values(layer, self._readings())

    def get_suggested_density(self, layer: Layer) -> str | None:
        if field.kind_of(layer.soil_type) != "soil":
            return None
        return describe.density_suggestion(layer, self._readings())

    @extend_schema_field(SoilFractureHintSerializer(allow_null=True))
    def get_suggested_fracturing(self, layer: Layer) -> dict[str, Any] | None:
        if field.kind_of(layer.soil_type) != "rock":
            return None
        hint = describe.fracturing_suggestion(layer)
        if hint is None:
            return None
        return {"value": hint.value, "low": hint.low, "high": hint.high}


class SoilDescribedBoreholeSerializer(serializers.ModelSerializer[Borehole]):
    layers = serializers.SerializerMethodField()
    spt = SoilSptSerializer(many=True, read_only=True)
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
            "water_depth",
            "water_reference",
            "ground_level",
            "layers",
            "spt",
        ]
        read_only_fields = fields

    @extend_schema_field(SoilDescribedLayerSerializer(many=True))
    def get_layers(self, hole: Borehole) -> list[dict[str, Any]]:
        readings = list(hole.spt.all())
        return list(
            SoilDescribedLayerSerializer(
                hole.layers.all(), many=True, context={"readings": readings}
            ).data
        )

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


class SoilTermsSerializer(serializers.Serializer[Any]):
    density = serializers.ListField(child=serializers.CharField())
    consistency = serializers.ListField(child=serializers.CharField())
    weathering = serializers.ListField(child=serializers.CharField())
    fracturing = serializers.ListField(child=serializers.CharField())


class SoilWaterSerializer(serializers.Serializer[Any]):
    measured_in = serializers.CharField()
    depth = serializers.DecimalField(max_digits=6, decimal_places=2)


class SoilDescriptionSerializer(serializers.ModelSerializer[BoreholeLog]):
    """The log as the engineer describes it, with suggestions and what is
    missing before approval."""

    mg = serializers.CharField(source="soil_project.mg", read_only=True)
    boreholes = SoilDescribedBoreholeSerializer(many=True, read_only=True)
    missing = serializers.SerializerMethodField()
    water = serializers.SerializerMethodField()
    terms = serializers.SerializerMethodField()
    log_checks = serializers.SerializerMethodField()

    class Meta:
        model = BoreholeLog
        fields = [
            "id",
            "soil_project",
            "mg",
            "status",
            "ground_level",
            "street_levels",
            "notes",
            "samples_request",
            "samples_due",
            "submitted_at",
            "boreholes",
            "missing",
            "water",
            "terms",
            "log_checks",
        ]
        read_only_fields = fields

    @extend_schema_field(SoilMissingSerializer(many=True))
    def get_missing(self, log: BoreholeLog) -> list[dict[str, Any]]:
        return list(SoilMissingSerializer(describe.missing(log), many=True).data)

    @extend_schema_field(SoilWaterSerializer(allow_null=True))
    def get_water(self, log: BoreholeLog) -> dict[str, Any] | None:
        """The shallowest water the driller measured: the form's default."""
        found = describe.borehole_water(log)
        if found is None:
            return None
        return dict(
            SoilWaterSerializer({"measured_in": found[0], "depth": found[1]}).data
        )

    @extend_schema_field(SoilTermsSerializer)
    def get_terms(self, log: BoreholeLog) -> dict[str, Any]:
        return {
            "density": _range_terms(describe.DENSITY),
            "consistency": _range_terms(describe.CONSISTENCY),
            "weathering": list(describe.WEATHERING),
            "fracturing": _fracture_terms(),
        }

    def get_log_checks(self, log: BoreholeLog) -> list[str]:
        return list(describe.LOG_CHECKS)


class SoilDescribeLayerWriteSerializer(serializers.Serializer[Any]):
    soil_type = serializers.CharField(max_length=200, required=False, allow_blank=True)
    colour = serializers.CharField(max_length=50, required=False, allow_blank=True)
    moisture = serializers.CharField(max_length=50, required=False, allow_blank=True)
    density = serializers.CharField(max_length=60, required=False, allow_blank=True)
    weathering = serializers.CharField(max_length=60, required=False, allow_blank=True)
    fracturing = serializers.CharField(max_length=60, required=False, allow_blank=True)
    boulders = serializers.CharField(max_length=30, required=False, allow_blank=True)
    boulders_percent = serializers.DecimalField(
        max_digits=5,
        decimal_places=2,
        min_value=0,
        max_value=100,
        required=False,
        allow_null=True,
    )
    note = serializers.CharField(max_length=500, required=False, allow_blank=True)


class SoilDescribeBoreholeWriteSerializer(serializers.Serializer[Any]):
    name = serializers.CharField(max_length=10)
    layers = SoilDescribeLayerWriteSerializer(many=True)


class SoilDescribeWriteSerializer(serializers.Serializer[Any]):
    boreholes = SoilDescribeBoreholeWriteSerializer(many=True)


class SoilCopySerializer(serializers.Serializer[Any]):
    copy_from = serializers.CharField(max_length=10)
    copy_to = serializers.CharField(max_length=10)


class SoilSamplesRequestSerializer(serializers.Serializer[Any]):
    what = serializers.CharField(max_length=300)
    due = serializers.DateField()


# Log approval and recommendations ----------------------------------------------


class SoilMessageSerializer(serializers.Serializer[Any]):
    message = serializers.CharField(max_length=4000)


class SoilSizeSerializer(serializers.Serializer[Any]):
    width = serializers.FloatField()
    length = serializers.FloatField()


class SoilParsedSerializer(serializers.Serializer[Any]):
    """What the text rules found in the engineer's message; each may be absent."""

    depth = serializers.FloatField(required=False)
    bearing = serializers.FloatField(required=False)
    es = serializers.FloatField(required=False)
    thickness = serializers.FloatField(required=False)
    water_depth = serializers.FloatField(required=False)
    sizes = SoilSizeSerializer(many=True, required=False)
    kind = serializers.CharField(required=False)
    basement = serializers.BooleanField(required=False)


def _decimal(**extra: Any) -> serializers.DecimalField:
    return serializers.DecimalField(max_digits=6, decimal_places=2, **extra)


class SoilValuesSerializer(serializers.Serializer[Any]):
    depth = _decimal(min_value=0)
    bearing = _decimal(min_value=0)
    fill_cm = serializers.DecimalField(
        max_digits=6,
        decimal_places=1,
        min_value=0,
        required=False,
        default=Decimal(0),
    )
    gravel_cm = serializers.DecimalField(
        max_digits=6,
        decimal_places=1,
        min_value=0,
        required=False,
        default=Decimal(0),
    )
    water_depth = _decimal(min_value=0, required=False, allow_null=True, default=None)
    base = serializers.ChoiceField(
        choices=Base.choices, required=False, default=Base.SOIL
    )
    note = serializers.CharField(max_length=500, required=False, allow_blank=True)


class SoilLogApproveSerializer(SoilValuesSerializer):
    checks = serializers.ListField(child=serializers.BooleanField(), max_length=20)
    engineer_message = serializers.CharField(
        max_length=4000, required=False, allow_blank=True
    )
    expected = serializers.IntegerField(required=False)


class SoilRecommendationsEditSerializer(serializers.Serializer[Any]):
    depth = _decimal(min_value=0, required=False)
    bearing = _decimal(min_value=0, required=False)
    fill_cm = serializers.DecimalField(
        max_digits=6, decimal_places=1, min_value=0, required=False
    )
    gravel_cm = serializers.DecimalField(
        max_digits=6, decimal_places=1, min_value=0, required=False
    )
    water_depth = _decimal(min_value=0, required=False, allow_null=True)
    base = serializers.ChoiceField(choices=Base.choices, required=False)
    note = serializers.CharField(max_length=500, required=False, allow_blank=True)
    reason = serializers.CharField(max_length=300)


class SoilRecommendationEditSerializer(serializers.ModelSerializer[RecommendationEdit]):
    actor_name = serializers.SerializerMethodField()

    class Meta:
        model = RecommendationEdit
        fields = ["reason", "before_text", "after_text", "actor_name", "at"]
        read_only_fields = fields

    def get_actor_name(self, edit: RecommendationEdit) -> str:
        return _name(edit.actor)


class SoilRecommendationsSerializer(serializers.ModelSerializer[Recommendations]):
    summary = serializers.SerializerMethodField()
    approved_by_name = serializers.SerializerMethodField()
    edits = SoilRecommendationEditSerializer(many=True, read_only=True)

    class Meta:
        model = Recommendations
        fields = [
            "depth",
            "bearing",
            "fill_cm",
            "gravel_cm",
            "excavation",
            "water_depth",
            "water_below",
            "water_source",
            "base",
            "note",
            "checks",
            "engineer_message",
            "parsed",
            "approved_at",
            "approved_by_name",
            "edited",
            "frozen_at",
            "summary",
            "edits",
        ]
        read_only_fields = fields

    def get_summary(self, recs: Recommendations) -> str:
        """«التأسيس … — التحمل … — على … — المياه …»; frozen once issued."""
        return describe.current_summary(recs)

    def get_approved_by_name(self, recs: Recommendations) -> str:
        return _name(recs.approved_by)


# The report -------------------------------------------------------------------


class SoilReportVersionSerializer(serializers.ModelSerializer[SoilReportVersion]):
    uploaded_by_name = serializers.SerializerMethodField()
    approved_by_name = serializers.SerializerMethodField()
    has_stamped = serializers.SerializerMethodField()

    class Meta:
        model = SoilReportVersion
        fields = [
            "number",
            "original_name",
            "uploaded_by_name",
            "uploaded_at",
            "is_correction",
            "correction_reason",
            "has_stamped",
            "stamp",
            "approved_at",
            "approved_by_name",
        ]
        read_only_fields = fields

    def get_uploaded_by_name(self, version: SoilReportVersion) -> str:
        return _name(version.uploaded_by)

    def get_approved_by_name(self, version: SoilReportVersion) -> str:
        return _name(version.approved_by)

    def get_has_stamped(self, version: SoilReportVersion) -> bool:
        return version.stamped_id is not None


class SoilWorkingFileSerializer(serializers.ModelSerializer[WorkingFile]):
    uploaded_by_name = serializers.SerializerMethodField()

    class Meta:
        model = WorkingFile
        fields = ["id", "name", "uploaded_by_name", "uploaded_at"]
        read_only_fields = fields

    def get_uploaded_by_name(self, row: WorkingFile) -> str:
        return _name(row.uploaded_by)


class SoilReportSerializer(serializers.ModelSerializer[SoilReport]):
    writer_name = serializers.SerializerMethodField()
    current_number = serializers.SerializerMethodField()
    served_number = serializers.SerializerMethodField()
    versions = SoilReportVersionSerializer(many=True, read_only=True)
    working_files = SoilWorkingFileSerializer(many=True, read_only=True)
    working_needed = serializers.SerializerMethodField()
    working_red = serializers.SerializerMethodField()
    verify_url = serializers.SerializerMethodField()
    writer_checks = serializers.SerializerMethodField()
    review_checks = serializers.SerializerMethodField()

    class Meta:
        model = SoilReport
        fields = [
            "writer",
            "writer_name",
            "due",
            "note",
            "assigned_at",
            "returns",
            "return_note",
            "current_number",
            "served_number",
            "reviewed_at",
            "working_since",
            "working_done_at",
            "working_needed",
            "working_red",
            "final_rejected_at",
            "final_reject_reason",
            "issued_at",
            "unpaid_reason",
            "verify_url",
            "versions",
            "working_files",
            "writer_checks",
            "review_checks",
        ]
        read_only_fields = fields

    def get_writer_name(self, report: SoilReport) -> str:
        return _name(report.writer)

    def get_current_number(self, report: SoilReport) -> int | None:
        version = report.current_version
        return version.number if version else None

    def get_served_number(self, report: SoilReport) -> int | None:
        version = report.served_version
        return version.number if version else None

    def get_working_needed(self, report: SoilReport) -> bool:
        return report.working_since is not None and report.working_done_at is None

    def get_working_red(self, report: SoilReport) -> bool:
        """Red 24 h after the review approval (D-139 #2); it never blocks."""
        if report.working_since is None or report.working_done_at is not None:
            return False
        return timezone.now() - report.working_since >= RED_AFTER

    def get_verify_url(self, report: SoilReport) -> str:
        """The QR's address, once the report is issued."""
        if report.issued_at is None:
            return ""
        return verify_url(report.token)

    def get_writer_checks(self, report: SoilReport) -> list[str]:
        return list(reports.WRITER_CHECKS)

    def get_review_checks(self, report: SoilReport) -> list[str]:
        return list(reports.REVIEW_CHECKS)


class SoilAssignSerializer(serializers.Serializer[Any]):
    writer = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(is_active=True)
    )
    due = serializers.DateField()
    note = serializers.CharField(max_length=300, required=False, allow_blank=True)
    expected = serializers.IntegerField(required=False)


class SoilChecksSerializer(serializers.Serializer[Any]):
    checks = serializers.ListField(child=serializers.BooleanField(), max_length=20)
    expected = serializers.IntegerField(required=False)


class SoilUploadSerializer(SoilChecksSerializer):
    file = serializers.PrimaryKeyRelatedField(queryset=StoredFile.objects.all())


class SoilReturnSerializer(serializers.Serializer[Any]):
    note = serializers.CharField(max_length=500)
    expected = serializers.IntegerField(required=False)


class SoilFinalApproveSerializer(serializers.Serializer[Any]):
    reason = serializers.CharField(max_length=300, required=False, allow_blank=True)
    expected = serializers.IntegerField(required=False)


class SoilFinalRejectSerializer(serializers.Serializer[Any]):
    reason = serializers.CharField(max_length=500)
    expected = serializers.IntegerField(required=False)


class SoilCorrectionSerializer(serializers.Serializer[Any]):
    file = serializers.PrimaryKeyRelatedField(queryset=StoredFile.objects.all())
    reason = serializers.CharField(max_length=300)


class SoilWorkingFileWriteSerializer(serializers.Serializer[Any]):
    file = serializers.PrimaryKeyRelatedField(queryset=StoredFile.objects.all())


# The final-approval queue (finalCard) ------------------------------------------------


class SoilFinalFilterSerializer(serializers.Serializer[Any]):
    state = serializers.ChoiceField(
        choices=[("wait", "wait"), ("rejected", "rejected"), ("issued", "issued")],
        required=False,
        default="wait",
    )


class SoilFinalCardSerializer(serializers.Serializer[Any]):
    id = serializers.IntegerField(source="project.pk")
    mg = serializers.CharField(source="project.mg")
    stage = serializers.IntegerField(source="project.stage")
    customer_name = serializers.CharField(source="project.customer.name")
    district = serializers.CharField(source="project.district")
    plot_number = serializers.CharField(source="project.plot_number")
    building_type = serializers.CharField(source="project.building_type")
    boreholes = serializers.IntegerField(source="project.boreholes")
    party_name = serializers.CharField(source="project.party_name")
    office_name = serializers.SerializerMethodField()
    is_trial = serializers.BooleanField(source="project.is_trial")
    pay_status = serializers.SerializerMethodField()
    pay_exception = serializers.SerializerMethodField()
    price = serializers.SerializerMethodField()
    paid = serializers.BooleanField()
    writer_name = serializers.CharField()
    due = serializers.DateField(allow_null=True)
    writing_seconds = serializers.IntegerField(allow_null=True)
    late = serializers.BooleanField(allow_null=True)
    returns = serializers.IntegerField()
    opened_on = serializers.DateField(source="project.opened_on")
    site_date = serializers.DateField(allow_null=True)
    days_to_site = serializers.IntegerField(allow_null=True)
    state = serializers.CharField()
    final_reject_reason = serializers.SerializerMethodField()
    unpaid_reason = serializers.SerializerMethodField()
    issued_at = serializers.SerializerMethodField()
    served_number = serializers.SerializerMethodField()

    def _money(self) -> bool:
        return bool(self.context.get("money", False))

    def get_office_name(self, card: dict[str, Any]) -> str:
        office = card["project"].office
        return office.name if office else ""

    def get_pay_status(self, card: dict[str, Any]) -> str | None:
        return card["project"].pay_status if self._money() else None

    def get_pay_exception(self, card: dict[str, Any]) -> str | None:
        return str(card["project"].pay_exception) if self._money() else None

    def get_price(self, card: dict[str, Any]) -> str | None:
        price = card["project"].price
        return str(price) if self._money() and price is not None else None

    def get_final_reject_reason(self, card: dict[str, Any]) -> str:
        report = card["report"]
        return report.final_reject_reason if report else ""

    def get_unpaid_reason(self, card: dict[str, Any]) -> str:
        report = card["report"]
        return report.unpaid_reason if report else ""

    def get_issued_at(self, card: dict[str, Any]) -> str | None:
        report = card["report"]
        if report is None or report.issued_at is None:
            return None
        return str(report.issued_at.isoformat())

    def get_served_number(self, card: dict[str, Any]) -> int | None:
        """The stamped version the QR opens, once issued."""
        report = card["report"]
        version = report.served_version if report else None
        return version.number if version else None


# The log sheet (boreLog, lab.js 4720; D-139 #1) --------------------------------------


class SoilSheetPhotoSerializer(serializers.ModelSerializer[SitePhoto]):
    url = serializers.SerializerMethodField()

    class Meta:
        model = SitePhoto
        fields = ["id", "slot", "borehole_name", "taken_at", "url"]
        read_only_fields = fields

    def get_url(self, photo: SitePhoto) -> str:
        return f"/api/v1/soil/field/logs/{photo.log_id}/photos/{photo.pk}/"


class SoilSheetProjectSerializer(serializers.ModelSerializer[SoilProject]):
    customer_name = serializers.CharField(source="customer.name", read_only=True)
    office_name = serializers.SerializerMethodField()
    utm = serializers.SerializerMethodField()

    class Meta:
        model = SoilProject
        fields = [
            "id",
            "mg",
            "is_trial",
            "opened_on",
            "customer_name",
            "office_name",
            "party_name",
            "building_type",
            "floors",
            "city",
            "district",
            "plan",
            "plot_number",
            "boreholes",
            "lat",
            "lng",
            "utm",
        ]
        read_only_fields = fields

    def get_office_name(self, project: SoilProject) -> str:
        return project.office.name if project.office else ""

    def get_utm(self, project: SoilProject) -> list[float] | None:
        found = services.utm_of(project)
        return [round(found[0], 2), round(found[1], 2)] if found else None


class SoilLogSheetSerializer(serializers.Serializer[Any]):
    """Everything the «SOIL BOREHOLES FORM IN SITE» print page shows."""

    project = SoilSheetProjectSerializer()
    log = SoilDescriptionSerializer()
    site_date = serializers.DateField(allow_null=True)
    driller_name = serializers.CharField()
    photos = SoilSheetPhotoSerializer(many=True)
    site_photo_slots = serializers.ListField(child=serializers.CharField())
    recommendations = SoilRecommendationsSerializer(allow_null=True)
