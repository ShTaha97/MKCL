from typing import Any

from rest_framework import serializers

from apps.core.models import StoredFile
from apps.settlement import calc, services
from apps.settlement.models import CalcMode, CalculationSet, Footing, SetFile

KINDS = [(kind.value, kind.value) for kind in calc.Kind]
TEMPLATE_NAMES = [(template.value, template.value) for template in calc.Template]
MAX_FOOTINGS = 50


class SizeSerializer(serializers.Serializer[Any]):
    """B x L in metres; the smaller one is taken as B."""

    width = serializers.FloatField(min_value=0.01, max_value=1000)
    length = serializers.FloatField(min_value=0.01, max_value=1000)


class InputsSerializer(serializers.Serializer[Any]):
    """The inputs every footing of a set shares."""

    kind = serializers.ChoiceField(choices=KINDS)
    bearing = serializers.FloatField(
        min_value=0.01,
        max_value=100,
        allow_null=True,
        required=False,
        help_text="Bearing capacity, kg/cm2 (q0 = x 100 kPa).",
    )
    es = serializers.FloatField(
        min_value=1, max_value=10_000_000, allow_null=True, required=False
    )
    depth = serializers.FloatField(
        min_value=0.01,
        max_value=100,
        allow_null=True,
        required=False,
        help_text="Founding depth D, m.",
    )
    thickness = serializers.FloatField(
        min_value=0.01,
        max_value=500,
        allow_null=True,
        required=False,
        help_text="Compressible layer H, m. Empty: the templates' 5 m.",
    )
    water_depth = serializers.FloatField(
        min_value=0,
        max_value=500,
        allow_null=True,
        required=False,
        help_text="Water level from the ground surface, m. Empty: no water.",
    )
    rock_cd = serializers.FloatField(
        min_value=0.01,
        max_value=100,
        allow_null=True,
        required=False,
        help_text="Cd; empty takes the guidance table by L/B.",
    )
    rock_q = serializers.FloatField(min_value=0.0001, max_value=1000, required=False)
    rock_v = serializers.FloatField(min_value=0, max_value=0.99, required=False)
    rock_j = serializers.FloatField(min_value=0.0001, max_value=10, required=False)
    rock_mr = serializers.FloatField(min_value=1, max_value=100_000, required=False)
    rock_qun = serializers.FloatField(
        min_value=0.0001, max_value=10_000, required=False
    )


class ComputeSerializer(InputsSerializer):
    footings = serializers.ListField(
        child=SizeSerializer(), min_length=1, max_length=MAX_FOOTINGS
    )


class ResultSerializer(serializers.Serializer[Any]):
    """One footing's result. Soil and rock fill different fields."""

    width = serializers.FloatField()
    length = serializers.FloatField()
    settlement = serializers.FloatField(
        allow_null=True, help_text="mm: the template's final cell."
    )
    error = serializers.CharField(
        allow_blank=True, help_text="Why there is no result, e.g. inputs_missing."
    )
    template = serializers.ChoiceField(
        choices=TEMPLATE_NAMES, allow_null=True, required=False
    )
    case = serializers.CharField(required=False)
    final_cell = serializers.CharField(required=False)
    delta_h = serializers.FloatField(required=False, help_text="B37, mm.")
    water_factor = serializers.FloatField(
        allow_null=True, required=False, help_text="Cw (Bowles)."
    )
    depth_factor = serializers.FloatField(required=False, help_text="Fox Iƒ.")
    i1 = serializers.FloatField(required=False)
    i2 = serializers.FloatField(required=False)
    q0 = serializers.FloatField(required=False, help_text="kPa.")
    thickness = serializers.FloatField(required=False)
    thickness_default = serializers.BooleanField(required=False)
    water_below = serializers.FloatField(
        allow_null=True, required=False, help_text="Dw, m below founding (I38)."
    )
    water_ignored = serializers.BooleanField(
        required=False, help_text="Mat: the template has no water correction."
    )
    em = serializers.FloatField(required=False, help_text="Rock: Em, MPa.")
    ratio = serializers.FloatField(required=False, help_text="Rock: L/B.")
    cd = serializers.FloatField(required=False)
    cd_from_table = serializers.BooleanField(required=False)


class ComputeResultSerializer(serializers.Serializer[Any]):
    footings = ResultSerializer(many=True)


class FootingSerializer(serializers.ModelSerializer[Footing]):
    result = ResultSerializer(source="details", read_only=True)
    file_name = serializers.SerializerMethodField(
        help_text="The workbook's name; null when there is no workbook."
    )

    class Meta:
        model = Footing
        fields = [
            "id",
            "width",
            "length",
            "settlement",
            "error_code",
            "result",
            "file_name",
        ]
        read_only_fields = fields

    def get_file_name(self, footing: Footing) -> str | None:
        calc_set = footing.calc_set
        if calc_set.mode != CalcMode.AUTO:
            return None
        return services.workbook_name(calc_set, footing)


class SetFileSerializer(serializers.ModelSerializer[SetFile]):
    size = serializers.IntegerField(source="file.size", read_only=True)

    class Meta:
        model = SetFile
        fields = ["id", "name", "size", "uploaded_by", "uploaded_at"]
        read_only_fields = fields


class CalculationSetSerializer(serializers.ModelSerializer[CalculationSet]):
    footings = FootingSerializer(many=True, read_only=True)
    files = SetFileSerializer(many=True, read_only=True)
    template = serializers.SerializerMethodField()
    case = serializers.SerializerMethodField()
    location = serializers.SerializerMethodField(help_text="Workbook cell B2.")
    header_english = serializers.SerializerMethodField(
        help_text="False while the header has Arabic: no download then."
    )

    class Meta:
        model = CalculationSet
        fields = [
            "id",
            *services.SET_FIELDS,
            "template",
            "case",
            "location",
            "header_english",
            "footings",
            "files",
            "created_by",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_template(self, calc_set: CalculationSet) -> str | None:
        template = services.SetInputs.of_set(calc_set).template
        return template.value if template else None

    def get_case(self, calc_set: CalculationSet) -> str:
        template = services.SetInputs.of_set(calc_set).template
        return calc.TEMPLATES[template].case if template else "Rock"

    def get_location(self, calc_set: CalculationSet) -> str:
        return services.header_of(calc_set).location

    def get_header_english(self, calc_set: CalculationSet) -> bool:
        return not services.header_of(calc_set).arabic_fields()


class CalculationSetRowSerializer(serializers.ModelSerializer[CalculationSet]):
    class Meta:
        model = CalculationSet
        fields = ["id", "reference", "tag", "kind", "mode", "created_at", "updated_at"]
        read_only_fields = fields


class SetWriteSerializer(InputsSerializer):
    reference = serializers.RegexField(
        r"^[A-Za-z]{1,6}-[0-9]{1,7}$", max_length=20, help_text="e.g. MG-1234."
    )
    tag = serializers.CharField(max_length=60, allow_blank=True, required=False)
    mode = serializers.ChoiceField(choices=CalcMode.choices, required=False)
    header_project = serializers.CharField(max_length=120, required=False)
    header_district = serializers.CharField(
        max_length=60, allow_blank=True, required=False
    )
    header_client = serializers.CharField(
        max_length=120, allow_blank=True, required=False
    )
    header_date = serializers.DateField(required=False)


class SetCreateSerializer(SetWriteSerializer):
    footings = serializers.ListField(
        child=SizeSerializer(), required=False, max_length=MAX_FOOTINGS
    )


class SetFilterSerializer(serializers.Serializer[Any]):
    reference = serializers.CharField(max_length=20, required=False)


class AttachFileSerializer(serializers.Serializer[Any]):
    file = serializers.PrimaryKeyRelatedField(
        queryset=StoredFile.objects.all(),
        help_text="The id of a finished upload (POST /uploads/, kind xlsx).",
    )
