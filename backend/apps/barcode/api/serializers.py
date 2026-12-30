"""The shapes of the barcode API. Rules live in `apps.barcode.services`.

The verification token is never part of any shape here (D-013).
"""

from typing import Any

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.accounts.models import User
from apps.barcode import policy
from apps.barcode.models import (
    BulkAction,
    BulkJob,
    Report,
    ReportEntry,
    ReportStatus,
    ReportType,
    ReportVersion,
)
from apps.core.models import StoredFile
from apps.master.models import Customer, EngineeringOffice, Project

# Named for the schema.
REPORT_STATUSES = ReportStatus.choices


# References ---------------------------------------------------------------------


class PersonSerializer(serializers.ModelSerializer[User]):
    display_name = serializers.CharField(source="get_full_name", read_only=True)

    class Meta:
        model = User
        fields = ["id", "display_name"]
        read_only_fields = fields


class TypeRefSerializer(serializers.ModelSerializer[ReportType]):
    class Meta:
        model = ReportType
        fields = ["id", "name", "code"]
        read_only_fields = fields


class ReportOfficeRefSerializer(serializers.ModelSerializer[EngineeringOffice]):
    class Meta:
        model = EngineeringOffice
        fields = ["id", "name"]
        read_only_fields = fields


class ReportCustomerRefSerializer(serializers.ModelSerializer[Customer]):
    class Meta:
        model = Customer
        fields = ["id", "code", "name", "mobile"]
        read_only_fields = fields


class ReportProjectRefSerializer(serializers.ModelSerializer[Project]):
    customer = ReportCustomerRefSerializer(read_only=True)

    class Meta:
        model = Project
        fields = ["id", "name", "district", "customer"]
        read_only_fields = fields


class VersionRefSerializer(serializers.ModelSerializer[ReportVersion]):
    has_stamped = serializers.SerializerMethodField()

    class Meta:
        model = ReportVersion
        fields = ["number", "original_name", "uploaded_at", "has_stamped"]
        read_only_fields = fields

    def get_has_stamped(self, version: ReportVersion) -> bool:
        return version.stamped_id is not None


# Report types -------------------------------------------------------------------


class ReportTypeSerializer(serializers.ModelSerializer[ReportType]):
    responsible_users = PersonSerializer(many=True, read_only=True)

    class Meta:
        model = ReportType
        fields = ["id", "name", "code", "responsible_users", "is_archived"]
        read_only_fields = fields


class ReportTypeWriteSerializer(serializers.Serializer[Any]):
    name = serializers.CharField(max_length=200)
    code = serializers.CharField(max_length=20, help_text="The number prefix.")
    responsible_users = serializers.PrimaryKeyRelatedField(
        many=True, queryset=User.objects.all(), required=False
    )
    is_archived = serializers.BooleanField(required=False)


# Reports ------------------------------------------------------------------------


class FlagsSerializer(serializers.Serializer[Any]):
    edit = serializers.BooleanField()
    editppl = serializers.BooleanField()
    upload = serializers.BooleanField()
    send = serializers.BooleanField()
    reject = serializers.BooleanField()
    final = serializers.BooleanField()
    reup = serializers.BooleanField()
    restamp = serializers.BooleanField()
    delete = serializers.BooleanField()
    vdel = serializers.BooleanField()
    versions = serializers.BooleanField()
    note = serializers.BooleanField()


class ReportRowSerializer(serializers.ModelSerializer[Report]):
    """A list row. Lists must use `queries.with_relations`."""

    type = TypeRefSerializer(read_only=True)
    project = ReportProjectRefSerializer(read_only=True, allow_null=True)
    office = ReportOfficeRefSerializer(read_only=True, allow_null=True)
    responsible = PersonSerializer(read_only=True, allow_null=True)
    approver = PersonSerializer(read_only=True, allow_null=True)
    has_file = serializers.SerializerMethodField()

    class Meta:
        model = Report
        fields = [
            "id",
            "number",
            "type",
            "status",
            "project",
            "office",
            "responsible",
            "approver",
            "created_at",
            "confirmed_at",
            "has_file",
        ]
        read_only_fields = fields

    def get_has_file(self, report: Report) -> bool:
        return report.current_version_id is not None


class ReportSerializer(ReportRowSerializer):
    """One report with what the user may do with it (`flags`)."""

    created_by = PersonSerializer(read_only=True, allow_null=True)
    confirmed_by = PersonSerializer(read_only=True, allow_null=True)
    current_version = VersionRefSerializer(read_only=True, allow_null=True)
    served_version = serializers.SerializerMethodField(
        help_text="The version whose stamped copy the barcode opens."
    )
    flags = serializers.SerializerMethodField()
    may_open_original = serializers.SerializerMethodField(
        help_text="False: asking for the original returns the stamped copy."
    )

    class Meta(ReportRowSerializer.Meta):
        fields = [
            *ReportRowSerializer.Meta.fields,
            "created_by",
            "confirmed",
            "confirmed_by",
            "current_version",
            "served_version",
            "stamp_version",
            "restamped",
            "old",
            "flags",
            "may_open_original",
        ]
        read_only_fields = fields

    def _user(self) -> User:
        user: User = self.context["request"].user
        return user

    @extend_schema_field(serializers.IntegerField(allow_null=True))
    def get_served_version(self, report: Report) -> int | None:
        served = report.served_version
        return served.number if served is not None else None

    @extend_schema_field(FlagsSerializer)
    def get_flags(self, report: Report) -> dict[str, bool]:
        return policy.flags(self._user(), report).as_dict()

    def get_may_open_original(self, report: Report) -> bool:
        return policy.may_open_original(self._user())


class ReportCreateSerializer(serializers.Serializer[Any]):
    number = serializers.CharField(max_length=200)
    type = serializers.PrimaryKeyRelatedField(queryset=ReportType.objects.all())
    project = serializers.PrimaryKeyRelatedField(queryset=Project.objects.all())
    office = serializers.PrimaryKeyRelatedField(
        queryset=EngineeringOffice.objects.all(),
        allow_null=True,
        required=False,
        help_text="Left out: the project's office. Null: none.",
    )
    responsible = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.all(), allow_null=True, required=False
    )
    approver = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.all(), allow_null=True, required=False
    )


class ReportEditSerializer(serializers.Serializer[Any]):
    number = serializers.CharField(max_length=200, required=False)
    type = serializers.PrimaryKeyRelatedField(
        queryset=ReportType.objects.all(), required=False
    )
    project = serializers.PrimaryKeyRelatedField(
        queryset=Project.objects.all(), required=False
    )
    office = serializers.PrimaryKeyRelatedField(
        queryset=EngineeringOffice.objects.all(), allow_null=True, required=False
    )


class PeopleSerializer(serializers.Serializer[Any]):
    responsible = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.all(), allow_null=True, required=False
    )
    approver = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.all(), allow_null=True, required=False
    )


class FileSerializer(serializers.Serializer[Any]):
    file = serializers.PrimaryKeyRelatedField(
        queryset=StoredFile.objects.all(),
        help_text="The id of a finished upload (POST /uploads/, kind pdf).",
    )


class RejectSerializer(serializers.Serializer[Any]):
    reason = serializers.CharField(max_length=2000)


class NoteSerializer(serializers.Serializer[Any]):
    text = serializers.CharField(max_length=2000)


class EntrySerializer(serializers.ModelSerializer[ReportEntry]):
    author = PersonSerializer(read_only=True, allow_null=True)

    class Meta:
        model = ReportEntry
        fields = ["id", "kind", "action", "text", "at", "author", "author_label"]
        read_only_fields = fields


class VersionSerializer(serializers.ModelSerializer[ReportVersion]):
    uploaded_by = PersonSerializer(read_only=True, allow_null=True)
    confirmed_by = PersonSerializer(read_only=True, allow_null=True)
    has_original = serializers.SerializerMethodField()
    has_stamped = serializers.SerializerMethodField()
    is_current = serializers.SerializerMethodField()
    is_live = serializers.SerializerMethodField(
        help_text="Its stamped copy is what the barcode opens now."
    )

    class Meta:
        model = ReportVersion
        fields = [
            "number",
            "original_name",
            "uploaded_by",
            "uploaded_at",
            "confirmed_by",
            "confirmed_at",
            "has_original",
            "has_stamped",
            "is_current",
            "is_live",
        ]
        read_only_fields = fields

    def get_has_original(self, version: ReportVersion) -> bool:
        return version.original_id is not None

    def get_has_stamped(self, version: ReportVersion) -> bool:
        return version.stamped_id is not None

    def get_is_current(self, version: ReportVersion) -> bool:
        return version.pk == version.report.current_version_id

    def get_is_live(self, version: ReportVersion) -> bool:
        return version.pk == version.report.served_version_id


class NextNumberSerializer(serializers.Serializer[Any]):
    next = serializers.CharField(help_text="Empty when there is nothing to follow.")
    last = serializers.CharField()


class NextNumberQuerySerializer(serializers.Serializer[Any]):
    type = serializers.PrimaryKeyRelatedField(queryset=ReportType.objects.all())


class DownloadQuerySerializer(serializers.Serializer[Any]):
    copy = serializers.ChoiceField(
        choices=["original", "stamped"],
        default="original",
        help_text=(
            "original: the uploaded file (the stamped copy for people who may not "
            "open originals of approved reports). stamped: the approved copy."
        ),
    )
    version = serializers.IntegerField(
        required=False,
        min_value=1,
        help_text="A previous version (barcode.report.view_versions).",
    )
    inline = serializers.BooleanField(default=False)


class ReportFilterSerializer(serializers.Serializer[Any]):
    """The query parameters of the list and the export."""

    q = serializers.CharField(required=False, max_length=200)
    status = serializers.ChoiceField(choices=REPORT_STATUSES, required=False)
    type = serializers.IntegerField(required=False, min_value=1)
    project = serializers.IntegerField(required=False, min_value=1)
    office = serializers.IntegerField(required=False, min_value=1)
    person = serializers.IntegerField(
        required=False, min_value=1, help_text="The responsible employee or approver."
    )
    created_from = serializers.DateField(required=False)
    created_to = serializers.DateField(required=False)
    my_tasks = serializers.BooleanField(required=False)
    restamp_candidates = serializers.BooleanField(required=False)


class DashboardSerializer(serializers.Serializer[Any]):
    reports = serializers.IntegerField(help_text="Not deleted, statuses 0-7.")
    by_status = serializers.DictField(child=serializers.IntegerField())
    my_tasks = serializers.IntegerField()
    customers = serializers.IntegerField()
    projects = serializers.IntegerField()
    users = serializers.IntegerField()


# Bulk jobs ----------------------------------------------------------------------


class BulkStartSerializer(serializers.Serializer[Any]):
    action = serializers.ChoiceField(choices=BulkAction.choices)
    reports = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        required=False,
        max_length=10_000,
    )
    all_candidates = serializers.BooleanField(
        default=False,
        help_text="Restamp only: every report whose stamp is out of date.",
    )

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if not attrs.get("reports") and not attrs.get("all_candidates"):
            raise serializers.ValidationError(
                {"reports": ["Choose at least one report."]}, code="required"
            )
        if attrs.get("all_candidates") and attrs["action"] != BulkAction.RESTAMP:
            raise serializers.ValidationError(
                {"all_candidates": ["Only for restamping."]}, code="invalid"
            )
        return attrs


# A job's failures past this many are only counted (D-153).
LISTED_FAILURES = 20


class BulkErrorSerializer(serializers.Serializer[Any]):
    report = serializers.IntegerField()
    number = serializers.CharField(help_text="Empty if the report no longer exists.")
    code = serializers.CharField()


class BulkJobSerializer(serializers.ModelSerializer[BulkJob]):
    total = serializers.SerializerMethodField()
    done = serializers.IntegerField(source="done_count", read_only=True)
    failed = serializers.IntegerField(source="failed_count", read_only=True)
    failures = serializers.SerializerMethodField()
    created_by = PersonSerializer(read_only=True)

    class Meta:
        model = BulkJob
        fields = [
            "id",
            "action",
            "state",
            "total",
            "done",
            "failed",
            "failures",
            "created_by",
            "created_at",
            "started_at",
            "finished_at",
        ]
        read_only_fields = fields

    def get_total(self, job: BulkJob) -> int:
        return len(job.report_ids)

    @extend_schema_field(BulkErrorSerializer(many=True))
    def get_failures(self, job: BulkJob) -> list[dict[str, Any]]:
        failed = [
            (pk, code)
            for pk in job.report_ids
            if (code := job.results.get(str(pk), "ok")) != "ok"
        ][:LISTED_FAILURES]
        reports = Report.objects.filter(pk__in=[pk for pk, _ in failed])
        numbers = dict(reports.values_list("pk", "number"))
        return [
            {"report": pk, "number": numbers.get(pk, ""), "code": code}
            for pk, code in failed
        ]
