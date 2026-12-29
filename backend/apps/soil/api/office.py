"""The soil office API (Phase 7, under /api/v1/soil/): description, samples,
log approval, recommendations, the report, final approval, and the log sheet.

No new permission codes (D-139 #8). Reading needs `lab.soil.view`; each action
checks its stage's code in the service: describe (`lab.soil.describe`),
writer and review (`lab.soil.review`), upload (`lab.soil.write`), final
approval (`lab.final_approve`). The summary may be edited by description and
review staff, final approvers and the lab manager.
"""

from typing import Any, cast

from django.db.models import Prefetch
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.serializers import Serializer
from rest_framework.views import APIView

from apps.access.checks import codes_for, requires, requires_any
from apps.accounts.models import User
from apps.core import files

from .. import describe, field, reports
from ..errors import LogNotReviewable, RecommendationsMissing, ReportMissing
from ..models import (
    Borehole,
    BoreholeLog,
    Recommendations,
    SitePhoto,
    SoilProject,
    SoilReport,
    SoilReportVersion,
    WorkingFile,
)
from . import office_serializers as o
from . import serializers as s
from .views import _context, _detail, _project

_VIEW = requires("lab.soil.view")
_DESCRIBE = requires("lab.soil.view", "lab.soil.describe")
_REVIEW = requires("lab.soil.view", "lab.soil.review")
_WRITE = requires("lab.soil.view", "lab.soil.write")
_WORKING = requires_any("lab.soil.write", "lab.soil.review")
_FINAL = requires("lab.soil.view", "lab.final_approve")
_RECS_EDIT = requires_any(
    "lab.soil.describe", "lab.soil.review", "lab.final_approve", "lab.alerts.view_all"
)
_BINARY = {
    (200, "application/octet-stream"): OpenApiResponse(response=OpenApiTypes.BINARY)
}


def _actor(request: Request) -> User:
    return cast("User", request.user)


def _name(user: User | None) -> str:
    if user is None:
        return ""
    return user.display_name or user.username


def _validated(serializer_class: type[Serializer[Any]], data: Any) -> dict[str, Any]:
    serializer = serializer_class(data=data)
    serializer.is_valid(raise_exception=True)
    return dict(serializer.validated_data)


@method_decorator(never_cache, name="dispatch")
class _OfficeView(APIView):
    permission_classes = [_VIEW]


def _log_of(project: SoilProject) -> BoreholeLog:
    boreholes = Borehole.objects.prefetch_related("layers", "spt")
    log = (
        BoreholeLog.objects.select_related("soil_project")
        .prefetch_related(Prefetch("boreholes", queryset=boreholes))
        .filter(soil_project=project)
        .first()
    )
    if log is None:
        raise LogNotReviewable()
    return log


def _description(project: SoilProject) -> Response:
    return Response(o.SoilDescriptionSerializer(_log_of(project)).data)


# Description (P7-T01) ----------------------------------------------------------


class DescriptionView(_OfficeView):
    def get_permissions(self) -> list[Any]:
        if self.request.method == "PUT":
            return [_DESCRIBE()]
        return [*super().get_permissions()]

    @extend_schema(
        operation_id="soilDescriptionRetrieve",
        responses={200: o.SoilDescriptionSerializer},
    )
    def get(self, request: Request, pk: int) -> Response:
        return _description(_project(pk))

    @extend_schema(
        operation_id="soilDescriptionSave",
        request=o.SoilDescribeWriteSerializer,
        responses={200: o.SoilDescriptionSerializer},
    )
    def put(self, request: Request, pk: int) -> Response:
        data = _validated(o.SoilDescribeWriteSerializer, request.data)
        project = _project(pk)
        describe.describe(_actor(request), project, data["boreholes"], request=request)
        return _description(project)


class DescriptionCopyView(_OfficeView):
    permission_classes = [_DESCRIBE]

    @extend_schema(
        operation_id="soilDescriptionCopy",
        request=o.SoilCopySerializer,
        responses={200: o.SoilDescriptionSerializer},
    )
    def post(self, request: Request, pk: int) -> Response:
        data = _validated(o.SoilCopySerializer, request.data)
        project = _project(pk)
        describe.copy_description(
            _actor(request),
            project,
            data["copy_from"],
            data["copy_to"],
            request=request,
        )
        return _description(project)


class SamplesRequestView(_OfficeView):
    permission_classes = [_DESCRIBE]

    @extend_schema(
        operation_id="soilSamplesRequest",
        request=o.SoilSamplesRequestSerializer,
        responses={200: o.SoilDescriptionSerializer},
    )
    def post(self, request: Request, pk: int) -> Response:
        data = _validated(o.SoilSamplesRequestSerializer, request.data)
        project = _project(pk)
        describe.request_samples(
            _actor(request), project, data["what"], data["due"], request=request
        )
        return _description(project)


class SamplesArrivedView(_OfficeView):
    permission_classes = [_DESCRIBE]

    @extend_schema(
        operation_id="soilSamplesArrived",
        request=None,
        responses={200: o.SoilDescriptionSerializer},
    )
    def post(self, request: Request, pk: int) -> Response:
        project = _project(pk)
        describe.samples_arrived(_actor(request), project, request=request)
        return _description(project)


# Log approval and recommendations -------------------------------------------------


class ParseMessageView(_OfficeView):
    """Reads the engineer's pasted message with text rules; changes nothing."""

    permission_classes = [_DESCRIBE]

    @extend_schema(
        operation_id="soilParseMessage",
        request=o.SoilMessageSerializer,
        responses={200: o.SoilParsedSerializer},
    )
    def post(self, request: Request, pk: int) -> Response:
        data = _validated(o.SoilMessageSerializer, request.data)
        _project(pk)
        parsed = describe.parse_message(data["message"])
        return Response(o.SoilParsedSerializer(parsed).data)


class LogApproveView(_OfficeView):
    permission_classes = [_DESCRIBE]

    @extend_schema(
        operation_id="soilLogApprove",
        request=o.SoilLogApproveSerializer,
        responses={200: s.SoilProjectDetailSerializer},
    )
    def post(self, request: Request, pk: int) -> Response:
        data = _validated(o.SoilLogApproveSerializer, request.data)
        describe.approve_log(_actor(request), _project(pk), data, request=request)
        return _detail(request, pk)


class RecommendationsView(_OfficeView):
    def get_permissions(self) -> list[Any]:
        if self.request.method == "PATCH":
            return [_VIEW(), _RECS_EDIT()]
        return [*super().get_permissions()]

    @extend_schema(
        operation_id="soilRecommendationsRetrieve",
        responses={200: o.SoilRecommendationsSerializer},
    )
    def get(self, request: Request, pk: int) -> Response:
        found = Recommendations.objects.filter(soil_project=_project(pk)).first()
        if found is None:
            raise RecommendationsMissing()
        return Response(o.SoilRecommendationsSerializer(found).data)

    @extend_schema(
        operation_id="soilRecommendationsEdit",
        request=o.SoilRecommendationsEditSerializer,
        responses={200: o.SoilRecommendationsSerializer},
    )
    def patch(self, request: Request, pk: int) -> Response:
        data = _validated(o.SoilRecommendationsEditSerializer, request.data)
        reason = data.pop("reason")
        recs = describe.edit_recommendations(
            _actor(request), _project(pk), data, reason, request=request
        )
        return Response(o.SoilRecommendationsSerializer(recs).data)


# The report (P7-T03) ----------------------------------------------------------------


class WriterListView(_OfficeView):
    """People who may write soil reports, for «معد التقرير»."""

    permission_classes = [_REVIEW]

    @extend_schema(
        operation_id="soilWritersList",
        responses={200: s.SoilPersonSerializer(many=True)},
    )
    def get(self, request: Request) -> Response:
        return Response(s.SoilPersonSerializer(reports.writers(), many=True).data)


def _action(
    name: str,
    permission: Any,
    body: type[Serializer[Any]] | None,
    run: Any,
) -> type[_OfficeView]:
    """A POST that runs `run(actor, project, data, request)` and answers with
    the project detail."""

    class View(_OfficeView):
        permission_classes = [permission]

        @extend_schema(
            operation_id=name,
            request=body,
            responses={200: s.SoilProjectDetailSerializer},
        )
        def post(self, request: Request, pk: int) -> Response:
            data = _validated(body, request.data) if body else {}
            run(_actor(request), _project(pk), data, request)
            return _detail(request, pk)

    View.__name__ = f"{name}View"
    return View


ReportAssignView = _action(
    "soilReportAssign",
    _REVIEW,
    o.SoilAssignSerializer,
    lambda actor, project, d, request: reports.assign_writer(
        actor,
        project,
        d["writer"],
        d["due"],
        d.get("note", ""),
        expected=d.get("expected"),
        request=request,
    ),
)
ReportUploadView = _action(
    "soilReportUpload",
    _WRITE,
    o.SoilUploadSerializer,
    lambda actor, project, d, request: reports.upload(
        actor,
        project,
        d["file"],
        d["checks"],
        expected=d.get("expected"),
        request=request,
    ),
)
ReportApproveView = _action(
    "soilReportApprove",
    _REVIEW,
    o.SoilChecksSerializer,
    lambda actor, project, d, request: reports.review_approve(
        actor, project, d["checks"], expected=d.get("expected"), request=request
    ),
)
ReportReturnView = _action(
    "soilReportReturn",
    _REVIEW,
    o.SoilReturnSerializer,
    lambda actor, project, d, request: reports.return_to_writer(
        actor, project, d["note"], expected=d.get("expected"), request=request
    ),
)
WorkingFileAddView = _action(
    "soilReportWorkingFileAdd",
    _WORKING,
    o.SoilWorkingFileWriteSerializer,
    lambda actor, project, d, request: reports.add_working_file(
        actor, project, d["file"], request=request
    ),
)
FinalApproveView = _action(
    "soilFinalApprove",
    _FINAL,
    o.SoilFinalApproveSerializer,
    lambda actor, project, d, request: reports.final_approve(
        actor,
        project,
        d.get("reason", ""),
        expected=d.get("expected"),
        request=request,
    ),
)
FinalRejectView = _action(
    "soilFinalReject",
    _FINAL,
    o.SoilFinalRejectSerializer,
    lambda actor, project, d, request: reports.final_reject(
        actor, project, d["reason"], expected=d.get("expected"), request=request
    ),
)
FinalCorrectView = _action(
    "soilFinalCorrect",
    _FINAL,
    o.SoilCorrectionSerializer,
    lambda actor, project, d, request: reports.issue_correction(
        actor, project, d["file"], d["reason"], request=request
    ),
)


def _report(pk: int) -> SoilReport:
    report = SoilReport.objects.filter(soil_project_id=pk).first()
    if report is None:
        raise ReportMissing()
    return report


class VersionFileView(_OfficeView):
    """A version's uploaded original, or its stamped copy (`?stamped=1`)."""

    @extend_schema(operation_id="soilReportVersionDownload", responses=_BINARY)
    def get(self, request: Request, pk: int, number: int) -> FileResponse:
        report = _report(pk)
        version = get_object_or_404(SoilReportVersion, report=report, number=number)
        mg = report.soil_project.mg
        if request.query_params.get("stamped"):
            if version.stamped is None:
                raise ReportMissing()
            return files.stream_file(version.stamped, filename=f"{mg}.pdf")
        return files.stream_file(
            version.original, filename=version.original_name or f"{mg}.pdf"
        )


class WorkingFileDownloadView(_OfficeView):
    @extend_schema(operation_id="soilReportWorkingFileDownload", responses=_BINARY)
    def get(self, request: Request, pk: int, file_pk: int) -> FileResponse:
        row = get_object_or_404(
            WorkingFile.objects.select_related("file"), pk=file_pk, report=_report(pk)
        )
        return files.stream_file(row.file, filename=row.name)


class FinalQueueView(_OfficeView):
    """«الاعتماد النهائي»: the cards waiting, sent back, or issued."""

    permission_classes = [_FINAL]

    @extend_schema(
        operation_id="soilFinalQueue",
        parameters=[o.SoilFinalFilterSerializer],
        responses={200: o.SoilFinalCardSerializer(many=True)},
    )
    def get(self, request: Request) -> Response:
        wanted = _validated(o.SoilFinalFilterSerializer, request.query_params)
        projects = reports.queue(wanted["state"])[:200]
        cards = [reports.card(project) for project in projects]
        context = {"money": "lab.money.view" in codes_for(_actor(request))}
        return Response(
            o.SoilFinalCardSerializer(cards, many=True, context=context).data
        )


# The log sheet (D-139 #1) -------------------------------------------------------------


def _sheet_photos(log: BoreholeLog) -> list[SitePhoto]:
    """The site photos N, S, E, W, then the borehole photos in borehole order."""
    sides = [str(slot) for slot in field.SITE_SLOTS]
    holes = {
        name: index
        for index, name in enumerate(
            log.boreholes.values_list("name", flat=True).order_by("position")
        )
    }

    def key(photo: SitePhoto) -> tuple[int, int, int]:
        if photo.slot in sides:
            return (0, sides.index(photo.slot), photo.pk)
        return (1, holes.get(photo.borehole_name, len(holes)), photo.pk)

    return sorted(log.photos.all(), key=key)


class LogSheetView(_OfficeView):
    """Everything the browser print page «SOIL BOREHOLES FORM IN SITE» shows."""

    @extend_schema(
        operation_id="soilLogSheet", responses={200: o.SoilLogSheetSerializer}
    )
    def get(self, request: Request, pk: int) -> Response:
        project = get_object_or_404(
            SoilProject.objects.select_related("customer", "office"), pk=pk
        )
        log = _log_of(project)
        body = {
            "project": project,
            "log": log,
            "site_date": reports.site_date(project),
            "driller_name": _name(log.arrived_by),
            "photos": _sheet_photos(log),
            "site_photo_slots": [str(slot) for slot in field.SITE_SLOTS],
            "recommendations": Recommendations.objects.filter(
                soil_project=project
            ).first(),
        }
        return Response(o.SoilLogSheetSerializer(body, context=_context(request)).data)
