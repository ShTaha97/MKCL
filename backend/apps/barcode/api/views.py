"""The barcode & reports API (under /api/v1/barcode/).

Every endpoint needs `barcode.access`. A report the user may not see does not
exist for them (404). The workflow rules and their flags are checked by
`apps.barcode.services`; the views add the section-wide codes.
"""

from typing import Any, cast

from django.db.models import QuerySet
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.utils.translation import gettext_lazy as _
from django.views.decorators.cache import never_cache
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import status
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.generics import ListAPIView
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.serializers import Serializer
from rest_framework.views import APIView

from apps.access.checks import requires, requires_any, requires_to_write
from apps.accounts.models import User
from apps.barcode import bulk, export, policy, queries, services
from apps.barcode.models import (
    BulkAction,
    BulkJob,
    EntryKind,
    Report,
    ReportType,
    ReportVersion,
)
from apps.core import files
from apps.core.models import StoredFile

from .serializers import (
    BulkJobSerializer,
    BulkStartSerializer,
    DashboardSerializer,
    DownloadQuerySerializer,
    EntrySerializer,
    FileSerializer,
    NextNumberQuerySerializer,
    NextNumberSerializer,
    NoteSerializer,
    PeopleSerializer,
    PersonSerializer,
    RejectSerializer,
    ReportCreateSerializer,
    ReportEditSerializer,
    ReportFilterSerializer,
    ReportRowSerializer,
    ReportSerializer,
    ReportTypeSerializer,
    ReportTypeWriteSerializer,
    VersionSerializer,
)

_ACCESS = requires("barcode.access")
_CREATE = requires_to_write("barcode.report.create")
_MANAGE_TYPES = requires_to_write("barcode.type.manage")
_VERSIONS = requires("barcode.report.view_versions")
_BULK = requires_any("barcode.report.final_approve", "barcode.report.restamp")
_BULK_CODES = {
    BulkAction.APPROVE: "barcode.report.final_approve",
    BulkAction.RESTAMP: "barcode.report.restamp",
}


def _actor(request: Request) -> User:
    return cast("User", request.user)


def _validated(
    serializer_class: type[Serializer[Any]], data: Any, *, partial: bool = False
) -> dict[str, Any]:
    serializer = serializer_class(data=data, partial=partial)
    serializer.is_valid(raise_exception=True)
    return dict(serializer.validated_data)


def _report(request: Request, pk: int) -> Report:
    found = queries.with_relations(policy.visible_reports(_actor(request)))
    return get_object_or_404(found, pk=pk)


def _respond(request: Request, pk: int, code: int = status.HTTP_200_OK) -> Response:
    """The report read again: the services change their own locked copy."""
    serializer = ReportSerializer(_report(request, pk), context={"request": request})
    return Response(serializer.data, status=code)


@method_decorator(never_cache, name="dispatch")
class _BarcodeView(APIView):
    """Personal data: never cached."""

    permission_classes = [_ACCESS]


# Report types (D-114) -------------------------------------------------------------


@extend_schema_view(
    get=extend_schema(operation_id="barcodeTypesList"),
    post=extend_schema(
        operation_id="barcodeTypesCreate",
        request=ReportTypeWriteSerializer,
        responses={201: ReportTypeSerializer},
    ),
)
class TypeListView(_BarcodeView, ListAPIView[ReportType]):
    """All types, archived ones last; a short list, so not paged."""

    permission_classes = [_ACCESS, _MANAGE_TYPES]
    serializer_class = ReportTypeSerializer
    pagination_class = None

    def get_queryset(self) -> QuerySet[ReportType]:
        return ReportType.objects.prefetch_related("responsible_users").order_by(
            "is_archived", "name", "pk"
        )

    def post(self, request: Request) -> Response:
        data = _validated(ReportTypeWriteSerializer, request.data)
        created = services.create_type(_actor(request), data, request=request)
        body = ReportTypeSerializer(self.get_queryset().get(pk=created.pk)).data
        return Response(body, status=status.HTTP_201_CREATED)


@extend_schema_view(
    get=extend_schema(operation_id="barcodeTypesRetrieve"),
    patch=extend_schema(
        operation_id="barcodeTypesPartialUpdate",
        request=ReportTypeWriteSerializer,
        responses={200: ReportTypeSerializer},
    ),
    delete=extend_schema(operation_id="barcodeTypesDestroy", responses={204: None}),
)
class TypeDetailView(_BarcodeView):
    permission_classes = [_ACCESS, _MANAGE_TYPES]
    serializer_class = ReportTypeSerializer

    def _type(self, pk: int) -> ReportType:
        types = ReportType.objects.prefetch_related("responsible_users")
        return get_object_or_404(types, pk=pk)

    def get(self, request: Request, pk: int) -> Response:
        return Response(ReportTypeSerializer(self._type(pk)).data)

    def patch(self, request: Request, pk: int) -> Response:
        data = _validated(ReportTypeWriteSerializer, request.data, partial=True)
        services.update_type(_actor(request), self._type(pk), data, request=request)
        return Response(ReportTypeSerializer(self._type(pk)).data)

    def delete(self, request: Request, pk: int) -> Response:
        services.delete_type(_actor(request), self._type(pk), request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)


# Reports --------------------------------------------------------------------------


@extend_schema_view(
    get=extend_schema(
        operation_id="barcodeReportsList", parameters=[ReportFilterSerializer]
    ),
    post=extend_schema(
        operation_id="barcodeReportsCreate",
        request=ReportCreateSerializer,
        responses={201: ReportSerializer},
    ),
)
class ReportListView(_BarcodeView, ListAPIView[Report]):
    """50 per page, newest first (spec §4.2)."""

    permission_classes = [_ACCESS, _CREATE]
    serializer_class = ReportRowSerializer

    def get_queryset(self) -> QuerySet[Report]:
        wanted = _validated(ReportFilterSerializer, self.request.query_params)
        return queries.filtered(_actor(self.request), wanted)

    def post(self, request: Request) -> Response:
        data = _validated(ReportCreateSerializer, request.data)
        report = services.create_report(_actor(request), data, request=request)
        return _respond(request, report.pk, status.HTTP_201_CREATED)


class ReportExportView(_BarcodeView):
    @extend_schema(
        operation_id="barcodeReportsExport",
        parameters=[ReportFilterSerializer],
        responses={
            (
                200,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            ): (OpenApiTypes.BINARY)
        },
    )
    def get(self, request: Request) -> HttpResponse:
        wanted = _validated(ReportFilterSerializer, request.query_params)
        reports = queries.filtered(_actor(request), wanted)[: export.MAX_ROWS]
        response = HttpResponse(
            export.workbook(reports),
            content_type=(
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            ),
        )
        response["Content-Disposition"] = 'attachment; filename="reports.xlsx"'
        response["Cache-Control"] = "private, no-store"
        return response


class NextNumberView(_BarcodeView):
    @extend_schema(
        operation_id="barcodeReportsNextNumber",
        parameters=[NextNumberQuerySerializer],
        responses={200: NextNumberSerializer},
    )
    def get(self, request: Request) -> Response:
        wanted = _validated(NextNumberQuerySerializer, request.query_params)
        return Response(services.next_number(wanted["type"]))


@extend_schema_view(
    get=extend_schema(
        operation_id="barcodeReportsRetrieve", responses={200: ReportSerializer}
    ),
    patch=extend_schema(
        operation_id="barcodeReportsPartialUpdate",
        request=ReportEditSerializer,
        responses={200: ReportSerializer},
    ),
    delete=extend_schema(operation_id="barcodeReportsDestroy", responses={204: None}),
)
class ReportDetailView(_BarcodeView):
    """`PATCH`: number, type, office, project. `DELETE`: to status 6, kept."""

    def get(self, request: Request, pk: int) -> Response:
        return _respond(request, pk)

    def patch(self, request: Request, pk: int) -> Response:
        report = _report(request, pk)
        data = _validated(ReportEditSerializer, request.data, partial=True)
        services.update_report(_actor(request), report, data, request=request)
        return _respond(request, pk)

    def delete(self, request: Request, pk: int) -> Response:
        services.delete_report(_actor(request), _report(request, pk), request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class PeopleView(_BarcodeView):
    @extend_schema(
        operation_id="barcodeReportsPeople",
        request=PeopleSerializer,
        responses={200: ReportSerializer},
    )
    def patch(self, request: Request, pk: int) -> Response:
        report = _report(request, pk)
        data = _validated(PeopleSerializer, request.data, partial=True)
        services.change_people(_actor(request), report, data, request=request)
        return _respond(request, pk)


class _ActionView(_BarcodeView):
    """`POST` one workflow action; answers with the report and its new flags."""

    def act(self, request: Request, report: Report) -> None:
        raise NotImplementedError

    def post(self, request: Request, pk: int) -> Response:
        self.act(request, _report(request, pk))
        return _respond(request, pk)


def _file(request: Request) -> StoredFile:
    stored: StoredFile = _validated(FileSerializer, request.data)["file"]
    return stored


@extend_schema_view(
    post=extend_schema(
        operation_id="barcodeReportsUpload",
        request=FileSerializer,
        responses={200: ReportSerializer},
    )
)
class UploadView(_ActionView):
    def act(self, request: Request, report: Report) -> None:
        services.upload_file(_actor(request), report, _file(request), request=request)


@extend_schema_view(
    post=extend_schema(
        operation_id="barcodeReportsReupload",
        request=FileSerializer,
        responses={200: ReportSerializer},
    )
)
class ReuploadView(_ActionView):
    def act(self, request: Request, report: Report) -> None:
        services.reupload_file(_actor(request), report, _file(request), request=request)


@extend_schema_view(
    post=extend_schema(
        operation_id="barcodeReportsSend",
        request=None,
        responses={200: ReportSerializer},
    )
)
class SendView(_ActionView):
    def act(self, request: Request, report: Report) -> None:
        services.send(_actor(request), report, request=request)


@extend_schema_view(
    post=extend_schema(
        operation_id="barcodeReportsReject",
        request=RejectSerializer,
        responses={200: ReportSerializer},
    )
)
class RejectView(_ActionView):
    def act(self, request: Request, report: Report) -> None:
        reason = _validated(RejectSerializer, request.data)["reason"]
        services.reject(_actor(request), report, reason, request=request)


@extend_schema_view(
    post=extend_schema(
        operation_id="barcodeReportsFinalApprove",
        request=None,
        responses={200: ReportSerializer},
    )
)
class FinalApproveView(_ActionView):
    def act(self, request: Request, report: Report) -> None:
        services.final_approve(_actor(request), report, request=request)


@extend_schema_view(
    post=extend_schema(
        operation_id="barcodeReportsRestamp",
        request=None,
        responses={200: ReportSerializer},
    )
)
class RestampView(_ActionView):
    def act(self, request: Request, report: Report) -> None:
        services.restamp(_actor(request), report, request=request)


class VersionListView(_BarcodeView):
    """Previous versions (spec §4.4: full users). Deleted ones are left out."""

    permission_classes = [_ACCESS, _VERSIONS]

    @extend_schema(
        operation_id="barcodeReportsVersions",
        responses={200: VersionSerializer(many=True)},
    )
    def get(self, request: Request, pk: int) -> Response:
        report = _report(request, pk)
        versions = (
            report.versions.filter(is_deleted=False)
            .select_related("report", "uploaded_by", "confirmed_by")
            .order_by("-number")
        )
        return Response(VersionSerializer(versions, many=True).data)


class VersionDetailView(_BarcodeView):
    @extend_schema(operation_id="barcodeReportsVersionsDestroy", responses={204: None})
    def delete(self, request: Request, pk: int, number: int) -> Response:
        report = _report(request, pk)
        services.delete_version(_actor(request), report, number, request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class HistoryView(_BarcodeView):
    """History lines and notes, oldest first."""

    @extend_schema(
        operation_id="barcodeReportsHistory",
        responses={200: EntrySerializer(many=True)},
    )
    def get(self, request: Request, pk: int) -> Response:
        report = _report(request, pk)
        entries = report.entries.select_related("author").order_by("at", "pk")
        return Response(EntrySerializer(entries, many=True).data)


class NoteView(_BarcodeView):
    @extend_schema(
        operation_id="barcodeReportsNotesCreate",
        request=NoteSerializer,
        responses={201: EntrySerializer},
    )
    def post(self, request: Request, pk: int) -> Response:
        report = _report(request, pk)
        text = _validated(NoteSerializer, request.data)["text"]
        entry = services.add_note(_actor(request), report, text, request=request)
        entry = report.entries.select_related("author").get(
            pk=entry.pk, kind=EntryKind.NOTE
        )
        return Response(EntrySerializer(entry).data, status=status.HTTP_201_CREATED)


class DownloadView(_BarcodeView):
    """Streams a report PDF through Django, never cached (D-059).

    Asking for the original of an approved version without `may_open_original`
    gives its stamped copy (spec §4.2).
    """

    @extend_schema(
        operation_id="barcodeReportsDownload",
        parameters=[DownloadQuerySerializer],
        responses={
            (200, "application/pdf"): OpenApiTypes.BINARY,
            404: OpenApiResponse(description="file_not_found or version_not_found"),
        },
    )
    def get(self, request: Request, pk: int) -> Any:
        report = _report(request, pk)
        user = _actor(request)
        wanted = _validated(DownloadQuerySerializer, request.query_params)
        version = self._version(user, report, wanted.get("version"), wanted["copy"])
        stored = version.stamped if wanted["copy"] == "stamped" else version.original
        stamped_instead = wanted["copy"] == "original" and version.stamped is not None
        if stamped_instead and not policy.may_open_original(user):
            # An approved report always leaves with its barcode (spec §4.2).
            stored = version.stamped
        if stored is None:
            raise NotFound(_("The file does not exist."), code="file_not_found")
        base = report.number.replace("/", "-").replace("\\", "-")
        if wanted.get("version"):
            base = f"{base} (نسخة {version.number})"
        name = (
            version.original_name
            if stored == version.original and version.original_name
            else f"{base}.pdf"
        )
        if not name.lower().endswith(".pdf"):
            name = f"{name}.pdf"
        return files.stream_file(stored, filename=name, inline=wanted["inline"])

    def _version(
        self, user: User, report: Report, number: int | None, copy: str
    ) -> ReportVersion:
        if number is None:
            chosen = (
                report.served_version if copy == "stamped" else report.current_version
            )
            if chosen is None:
                raise NotFound(_("The file does not exist."), code="file_not_found")
            return chosen
        if not policy.has(user, "barcode.report.view_versions"):
            raise PermissionDenied(
                _("Previous versions are for management only."),
                code="versions_denied",
            )
        found = report.versions.filter(number=number, is_deleted=False).first()
        if found is None:
            raise services.VersionNotFound
        return found


# Section-wide -------------------------------------------------------------------


class DashboardView(_BarcodeView):
    @extend_schema(
        operation_id="barcodeDashboard", responses={200: DashboardSerializer}
    )
    def get(self, request: Request) -> Response:
        return Response(DashboardSerializer(queries.dashboard(_actor(request))).data)


class MemberListView(_BarcodeView):
    """The section's people, for the responsible and approver pickers."""

    @extend_schema(
        operation_id="barcodeMembers", responses={200: PersonSerializer(many=True)}
    )
    def get(self, request: Request) -> Response:
        people = policy.members().order_by("display_name", "username")
        return Response(PersonSerializer(people, many=True).data)


@extend_schema_view(
    get=extend_schema(operation_id="barcodeJobsList"),
    post=extend_schema(
        operation_id="barcodeJobsCreate",
        request=BulkStartSerializer,
        responses={201: BulkJobSerializer},
    ),
)
class BulkJobListView(_BarcodeView, ListAPIView[BulkJob]):
    """The user's own bulk jobs, newest first."""

    permission_classes = [_ACCESS, _BULK]
    serializer_class = BulkJobSerializer

    def get_queryset(self) -> QuerySet[BulkJob]:
        return BulkJob.objects.filter(created_by=_actor(self.request)).select_related(
            "created_by"
        )

    def post(self, request: Request) -> Response:
        user = _actor(request)
        data = _validated(BulkStartSerializer, request.data)
        action = data["action"]
        if not policy.has(user, _BULK_CODES[action]):
            raise PermissionDenied
        ids = (
            bulk.restamp_candidates(user) if data["all_candidates"] else data["reports"]
        )
        job = bulk.start(user, action, ids, request=request)
        body = BulkJobSerializer(self.get_queryset().get(pk=job.pk)).data
        return Response(body, status=status.HTTP_201_CREATED)


class BulkJobDetailView(_BarcodeView):
    permission_classes = [_ACCESS, _BULK]

    @extend_schema(
        operation_id="barcodeJobsRetrieve", responses={200: BulkJobSerializer}
    )
    def get(self, request: Request, pk: int) -> Response:
        jobs = BulkJob.objects.filter(created_by=_actor(request))
        job = get_object_or_404(jobs.select_related("created_by"), pk=pk)
        return Response(BulkJobSerializer(job).data)
