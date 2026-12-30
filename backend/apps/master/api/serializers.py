"""The shapes of the master-data API. Rules live in `apps.master.services`.

A full ID/CR number is only ever written, or returned by `IdNumberSerializer`.
"""

from typing import Any

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.accounts.models import User
from apps.master.models import Customer, EngineeringOffice, Plot, PlotOwner, Project

_TRUE_FALSE = ["true", "false"]
# Named for the schema (`ENUM_NAME_OVERRIDES`).
CUSTOMER_KINDS = Customer.Kind.choices


# References to other records ----------------------------------------------------


class OfficeRefSerializer(serializers.ModelSerializer[EngineeringOffice]):
    class Meta:
        model = EngineeringOffice
        fields = ["id", "name"]
        read_only_fields = fields


class CustomerRefSerializer(serializers.ModelSerializer[Customer]):
    class Meta:
        model = Customer
        fields = ["id", "code", "name"]
        read_only_fields = fields


class PlotRefSerializer(serializers.ModelSerializer[Plot]):
    class Meta:
        model = Plot
        fields = ["id", "city", "key"]
        read_only_fields = fields


class ApproverSerializer(serializers.ModelSerializer[User]):
    class Meta:
        model = User
        fields = ["id", "display_name"]
        read_only_fields = fields


# Records as they are read -------------------------------------------------------


class CustomerSerializer(serializers.ModelSerializer[Customer]):
    """Lists must `select_related("usual_office")`."""

    id_masked = serializers.CharField(read_only=True)
    usual_office = OfficeRefSerializer(read_only=True, allow_null=True)

    class Meta:
        model = Customer
        fields = [
            "id",
            "code",
            "name",
            "kind",
            "id_masked",
            "mobile",
            "mobile2",
            "email",
            "usual_office",
            "notes",
            "is_archived",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [name for name in fields if name != "usual_office"]


class DuplicateCustomerSerializer(serializers.ModelSerializer[Customer]):
    class Meta:
        model = Customer
        fields = ["id", "code", "name", "mobile", "is_archived"]
        read_only_fields = fields


class IdNumberSerializer(serializers.Serializer[Any]):
    id_number = serializers.CharField()


class FindByIdSerializer(serializers.Serializer[Any]):
    id_number = serializers.CharField(
        allow_blank=True, help_text="The whole ID or CR number."
    )


class OfficeSerializer(serializers.ModelSerializer[EngineeringOffice]):
    class Meta:
        model = EngineeringOffice
        fields = ["id", "name", "cr", "contact", "phone", "email", "is_archived"]
        read_only_fields = fields


class PlotOwnerSerializer(serializers.ModelSerializer[PlotOwner]):
    customer = CustomerRefSerializer(read_only=True, allow_null=True)

    class Meta:
        model = PlotOwner
        fields = ["name", "customer", "since", "is_current"]
        read_only_fields = ["name", "since", "is_current"]


class PlotSerializer(serializers.ModelSerializer[Plot]):
    """Lists must `select_related("approved_by")` and prefetch `owners` in order."""

    approved_by = ApproverSerializer(read_only=True, allow_null=True)
    owners = serializers.SerializerMethodField()

    class Meta:
        model = Plot
        fields = [
            "id",
            "city",
            "plan",
            "plot_number",
            "key",
            "district",
            "id_type",
            "deed_number",
            "deed_date",
            "area_m2",
            "lat",
            "lng",
            "approved_by",
            "approved_at",
            "owners",
            "is_archived",
        ]
        read_only_fields = [
            name for name in fields if name not in ("approved_by", "owners")
        ]

    @extend_schema_field(PlotOwnerSerializer(many=True))
    def get_owners(self, plot: Plot) -> list[dict[str, Any]]:
        return list(PlotOwnerSerializer(plot.owners.all(), many=True).data)


class ProjectSerializer(serializers.ModelSerializer[Project]):
    """Lists must `select_related("customer", "office", "plot")`."""

    customer = CustomerRefSerializer(read_only=True)
    office = OfficeRefSerializer(read_only=True, allow_null=True)
    plot = PlotRefSerializer(read_only=True, allow_null=True)

    class Meta:
        model = Project
        fields = [
            "id",
            "name",
            "customer",
            "office",
            "plot",
            "district",
            "land_number",
            "is_archived",
            "created_at",
        ]
        read_only_fields = [
            "id",
            "name",
            "district",
            "land_number",
            "is_archived",
            "created_at",
        ]


# Records as they are written ----------------------------------------------------
# A key left out stays out of `validated_data`: it is not the same as null.


def _text(max_length: int) -> serializers.CharField:
    return serializers.CharField(
        max_length=max_length, required=False, allow_blank=True
    )


class CustomerWriteSerializer(serializers.Serializer[Any]):
    name = serializers.CharField(max_length=200)
    kind = serializers.ChoiceField(choices=CUSTOMER_KINDS, required=False)
    id_number = serializers.CharField(
        required=False,
        allow_blank=True,
        write_only=True,
        help_text="The ID or CR number. Empty clears it.",
    )
    mobile = _text(32)
    mobile2 = _text(32)
    email = serializers.EmailField(max_length=254, required=False, allow_blank=True)
    usual_office = serializers.PrimaryKeyRelatedField(
        queryset=EngineeringOffice.objects.all(), required=False, allow_null=True
    )
    notes = serializers.CharField(required=False, allow_blank=True)


class OfficeWriteSerializer(serializers.Serializer[Any]):
    name = serializers.CharField(max_length=200)
    cr = _text(32)
    contact = _text(150)
    phone = _text(32)
    email = serializers.EmailField(max_length=254, required=False, allow_blank=True)


class PlotWriteSerializer(serializers.Serializer[Any]):
    city = _text(100)
    plan = serializers.CharField(max_length=100)
    plot_number = serializers.CharField(max_length=50)
    district = _text(100)
    id_type = serializers.ChoiceField(
        choices=Plot.IdType.choices, required=False, allow_blank=True
    )
    deed_number = _text(64)
    deed_date = serializers.DateField(required=False, allow_null=True)
    area_m2 = serializers.DecimalField(
        max_digits=12, decimal_places=2, required=False, allow_null=True
    )
    lat = serializers.DecimalField(
        max_digits=9, decimal_places=6, required=False, allow_null=True
    )
    lng = serializers.DecimalField(
        max_digits=9, decimal_places=6, required=False, allow_null=True
    )


class PlotOwnerWriteSerializer(serializers.Serializer[Any]):
    name = serializers.CharField(max_length=200)
    customer = serializers.PrimaryKeyRelatedField(
        queryset=Customer.objects.all(), required=False, allow_null=True
    )
    since = serializers.DateField(required=False, allow_null=True)


class ProjectWriteSerializer(serializers.Serializer[Any]):
    name = serializers.CharField(max_length=200)
    customer = serializers.PrimaryKeyRelatedField(queryset=Customer.objects.all())
    office = serializers.PrimaryKeyRelatedField(
        queryset=EngineeringOffice.objects.all(),
        required=False,
        allow_null=True,
        help_text="Left out on a new project: the customer's usual office.",
    )
    plot = serializers.PrimaryKeyRelatedField(
        queryset=Plot.objects.all(), required=False, allow_null=True
    )
    district = _text(100)
    land_number = _text(50)


# Query parameters ---------------------------------------------------------------


class ListFilterSerializer(serializers.Serializer[Any]):
    q = serializers.CharField(required=False, allow_blank=True)
    # Not a BooleanField: that reads a missing query parameter as False.
    archived = serializers.ChoiceField(
        choices=_TRUE_FALSE,
        required=False,
        help_text='"true" lists only the archived records.',
    )


class CustomerFilterSerializer(ListFilterSerializer):
    q = serializers.CharField(
        required=False,
        allow_blank=True,
        help_text=(
            "Part of the name or code, or of a mobile when it looks like a phone."
        ),
    )
    kind = serializers.ChoiceField(choices=CUSTOMER_KINDS, required=False)


class PlotFilterSerializer(ListFilterSerializer):
    approved = serializers.ChoiceField(choices=_TRUE_FALSE, required=False)


class ProjectFilterSerializer(ListFilterSerializer):
    customer = serializers.IntegerField(required=False, min_value=1)
    office = serializers.IntegerField(required=False, min_value=1)
    plot = serializers.IntegerField(required=False, min_value=1)


class DuplicateQuerySerializer(serializers.Serializer[Any]):
    name = serializers.CharField(required=False, allow_blank=True)
    mobile = serializers.CharField(required=False, allow_blank=True)
    mobile2 = serializers.CharField(required=False, allow_blank=True)
    exclude = serializers.IntegerField(
        required=False, min_value=1, help_text="The customer being edited."
    )
