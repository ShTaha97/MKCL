"""The soil API (under /api/v1/soil/; Phase 6).

Reading needs `lab.soil.view`. Each stage's work needs its own code (D-127):
registration `lab.soil.register`, the board `lab.soil.dispatch`, the field
`lab.soil.drill`, plot approval `master.plot.approve`. Prices and payments are
shown only to holders of `lab.money.view`.
"""

import datetime
from typing import Any, cast

from django.db.models import QuerySet
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import status
from rest_framework.exceptions import PermissionDenied
from rest_framework.generics import ListAPIView
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.serializers import Serializer
from rest_framework.views import APIView

from apps.access.checks import codes_for, requires, requires_any
from apps.accounts.models import User
from apps.core import files, idempotency
from apps.lab.models import InboxItem

from .. import dispatch, field, geo, reports, services, workflow
from ..errors import DeedMissing, StageChanged, field_error
from ..models import BoreholeLog, Lane, Rig, SitePhoto, SoilProject, Stage, Stop
from . import serializers as s

_VIEW = requires("lab.soil.view")
_REGISTER = requires("lab.soil.view", "lab.soil.register")
_DISPATCH = requires("lab.soil.view", "lab.soil.dispatch")
_PLOT_APPROVE = requires("lab.soil.view", "master.plot.approve")
_PLOT_LINK = requires("lab.soil.view", "lab.soil.register", "master.plot.edit")
_CONVERT = requires("lab.inbox.manage", "lab.soil.register")
_DRILL = requires("lab.soil.drill")
_FIELD_READ = requires_any("lab.soil.drill", "lab.soil.view")
_RIGS_READ = requires_any("lab.soil.view", "lab.soil.drill")
_LAB = requires("lab.access")

MONEY_FIELDS = s.MONEY_FIELDS


def _actor(request: Request) -> User:
    return cast("User", request.user)


def _validated(
    serializer_class: type[Serializer[Any]], data: Any, *, partial: bool = False
) -> dict[str, Any]:
    serializer = serializer_class(data=data, partial=partial)
    serializer.is_valid(raise_exception=True)
    return dict(serializer.validated_data)


def _context(request: Request) -> dict[str, Any]:
    codes = codes_for(_actor(request))
    return {
        "money": "lab.money.view" in codes,
        "final": "lab.final_approve" in codes,
        "user": _actor(request),
    }


def _without_money(request: Request, data: dict[str, Any]) -> dict[str, Any]:
    """Someone who may not see money may not set it either."""
    if _context(request)["money"]:
        return data
    return {k: v for k, v in data.items() if k not in MONEY_FIELDS}


def _projects() -> QuerySet[SoilProject]:
    return SoilProject.objects.select_related("customer", "plot")


def _project(pk: int) -> SoilProject:
    return get_object_or_404(_projects(), pk=pk)


def _detail(request: Request, pk: int, code: int = status.HTTP_200_OK) -> Response:
    project = get_object_or_404(
        _projects()
        .select_related("borehole_log")
        .prefetch_related("stage_events__actor", "log_lines"),
        pk=pk,
    )
    body = s.SoilProjectDetailSerializer(project, context=_context(request)).data
    return Response(body, status=code)


@method_decorator(never_cache, name="dispatch")
class _SoilView(APIView):
    permission_classes = [_VIEW]


# Projects -----------------------------------------------------------------------


@extend_schema_view(
    get=extend_schema(
        operation_id="soilProjectsList", parameters=[s.SoilProjectFilterSerializer]
    ),
    post=extend_schema(
        operation_id="soilProjectsCreate",
        request=s.SoilProjectWriteSerializer,
        responses={
            201: s.SoilProjectDetailSerializer,
            200: s.SoilProjectDetailSerializer,
        },
    ),
)
class ProjectListView(_SoilView, ListAPIView[SoilProject]):
    serializer_class = s.SoilProjectSerializer

    def get_permissions(self) -> list[Any]:
        if self.request.method == "POST":
            return [_REGISTER()]
        return [*super().get_permissions()]

    def get_serializer_context(self) -> dict[str, Any]:
        return {**super().get_serializer_context(), **_context(self.request)}

    def get_queryset(self) -> QuerySet[SoilProject]:
        wanted = _validated(s.SoilProjectFilterSerializer, self.request.query_params)
        projects = _projects()
        if "stage" in wanted:
            projects = projects.filter(stage=wanted["stage"])
        return s.projects_for_search(projects, wanted.get("q", ""))

    def post(self, request: Request) -> Response:
        data = _without_money(
            request, _validated(s.SoilProjectWriteSerializer, request.data)
        )
        if data.get("new_customer") and "master.customer.create" not in codes_for(
            _actor(request)
        ):
            raise PermissionDenied()
        project, created = services.register(
            _actor(request),
            data,
            client_uuid=idempotency.client_uuid_from(request),
            request=request,
        )
        code = status.HTTP_201_CREATED if created else status.HTTP_200_OK
        return _detail(request, project.pk, code)


@extend_schema_view(
    get=extend_schema(operation_id="soilProjectsRetrieve"),
    patch=extend_schema(operation_id="soilProjectsPartialUpdate"),
)
class ProjectDetailView(_SoilView):
    def get_permissions(self) -> list[Any]:
        if self.request.method == "PATCH":
            return [_REGISTER()]
        return [*super().get_permissions()]

    @extend_schema(responses={200: s.SoilProjectDetailSerializer})
    def get(self, request: Request, pk: int) -> Response:
        return _detail(request, pk)

    @extend_schema(
        request=s.SoilProjectUpdateSerializer,
        responses={200: s.SoilProjectDetailSerializer},
    )
    def patch(self, request: Request, pk: int) -> Response:
        data = _without_money(
            request,
            _validated(s.SoilProjectUpdateSerializer, request.data, partial=True),
        )
        services.update_project(_actor(request), _project(pk), data, request=request)
        return _detail(request, pk)


class StageView(_SoilView):
    """A manual stage move; the workflow checks the stage's permission."""

    @extend_schema(
        operation_id="soilProjectsStage",
        request=s.SoilStageMoveSerializer,
        responses={200: s.SoilProjectDetailSerializer},
    )
    def post(self, request: Request, pk: int) -> Response:
        data = _validated(s.SoilStageMoveSerializer, request.data)
        project = _project(pk)
        actor = _actor(request)
        if data.get("expected") not in (None, project.stage):
            raise StageChanged()
        note = data.get("note", "")
        if project.stage == Stage.REGISTRATION and data["to"] == Stage.SCHEDULING:
            services.advance_big(actor, project, request=request)
        elif (project.stage, data["to"]) == (Stage.REPORT_REVIEW, Stage.WRITING):
            # The send-backs of the report keep their counter and reason (P7).
            reports.return_to_writer(
                actor, project, note, expected=data.get("expected"), request=request
            )
        elif (project.stage, data["to"]) == (Stage.FINAL_APPROVAL, Stage.REPORT_REVIEW):
            reports.final_reject(
                actor, project, note, expected=data.get("expected"), request=request
            )
        else:
            workflow.move(
                actor,
                project,
                data["to"],
                note=data.get("note", ""),
                expected=data.get("expected"),
                request=request,
            )
        return _detail(request, pk)


class DeliverView(_SoilView):
    @extend_schema(
        operation_id="soilProjectsDeliver",
        request=None,
        responses={200: s.SoilProjectDetailSerializer},
    )
    def post(self, request: Request, pk: int) -> Response:
        workflow.deliver(_actor(request), _project(pk), request=request)
        return _detail(request, pk)


class LocationView(_SoilView):
    permission_classes = [_REGISTER]

    @extend_schema(
        operation_id="soilProjectsLocation",
        request=s.SoilLocationSerializer,
        responses={200: s.SoilProjectDetailSerializer},
    )
    def post(self, request: Request, pk: int) -> Response:
        data = _validated(s.SoilLocationSerializer, request.data)
        services.set_location(_actor(request), _project(pk), data, request=request)
        return _detail(request, pk)


class DeedView(_SoilView):
    def get_permissions(self) -> list[Any]:
        if self.request.method == "POST":
            return [_REGISTER()]
        return [*super().get_permissions()]

    @extend_schema(
        operation_id="soilDeedDownload",
        responses={
            (200, "application/octet-stream"): OpenApiResponse(
                response=OpenApiTypes.BINARY
            )
        },
    )
    def get(self, request: Request, pk: int) -> FileResponse:
        project = _project(pk)
        if project.deed_file is None:
            raise DeedMissing()
        return files.stream_file(project.deed_file, filename=f"{project.mg}_صك")

    @extend_schema(
        operation_id="soilDeedAttach",
        request=s.SoilFileSerializer,
        responses={200: s.SoilProjectDetailSerializer},
    )
    def post(self, request: Request, pk: int) -> Response:
        data = _validated(s.SoilFileSerializer, request.data)
        services.attach_deed(
            _actor(request), _project(pk), data["file"], request=request
        )
        return _detail(request, pk)


class DeedReadView(_SoilView):
    permission_classes = [_REGISTER]

    @extend_schema(
        operation_id="soilDeedRead",
        request=None,
        responses={200: s.SoilProjectDetailSerializer},
    )
    def post(self, request: Request, pk: int) -> Response:
        services.read_deed(_actor(request), _project(pk), request=request)
        return _detail(request, pk)


class DeedConfirmView(_SoilView):
    permission_classes = [_REGISTER]

    @extend_schema(
        operation_id="soilDeedConfirm",
        request=s.SoilDeedConfirmSerializer,
        responses={200: s.SoilProjectDetailSerializer},
    )
    def post(self, request: Request, pk: int) -> Response:
        data = _validated(s.SoilDeedConfirmSerializer, request.data)
        services.confirm_deed(
            _actor(request), _project(pk), data["values"], request=request
        )
        return _detail(request, pk)


def _project_action(
    name: str, permission: Any, action: Any, body: type[Serializer[Any]] | None
) -> type[_SoilView]:
    class View(_SoilView):
        permission_classes = [permission]

        @extend_schema(
            operation_id=name,
            request=body,
            responses={200: s.SoilProjectDetailSerializer},
        )
        def post(self, request: Request, pk: int) -> Response:
            extra = _validated(body, request.data) if body else {}
            action(_actor(request), _project(pk), request=request, **extra)
            return _detail(request, pk)

    View.__name__ = f"{name}View"
    return View


PlotLinkView = _project_action("soilPlotLink", _PLOT_LINK, services.link_plot, None)
PlotApproveView = _project_action(
    "soilPlotApprove", _PLOT_APPROVE, services.approve_plot, None
)
PlotReturnView = _project_action(
    "soilPlotReturn", _PLOT_APPROVE, services.return_plot, s.SoilReasonSerializer
)
HoldResolveView = _project_action(
    "soilHoldResolve", _DISPATCH, field.resolve_hold, s.SoilNoteSerializer
)


class GeoConvertView(_SoilView):
    permission_classes = [_LAB]

    @extend_schema(
        operation_id="soilGeoConvert",
        request=s.SoilLocationSerializer,
        responses={200: s.SoilPointSerializer},
    )
    def post(self, request: Request) -> Response:
        data = _validated(s.SoilLocationSerializer, request.data)
        point = services.resolve_point(data)
        if point is None:
            raise field_error("location", "required", "Give a map link or coordinates.")
        easting, northing = geo.to_utm(point.lat, point.lng)
        body = {
            "lat": round(point.lat, 7),
            "lng": round(point.lng, 7),
            "approximate": point.approximate,
            "easting": round(easting, 2),
            "northing": round(northing, 2),
        }
        return Response(s.SoilPointSerializer(body).data)


class InboxConvertView(_SoilView):
    permission_classes = [_CONVERT]

    @extend_schema(
        operation_id="soilInboxConvert",
        request=s.SoilConvertSerializer,
        responses={201: s.SoilProjectDetailSerializer},
    )
    def post(self, request: Request, pk: int) -> Response:
        data = _without_money(
            request, _validated(s.SoilConvertSerializer, request.data)
        )
        if data.get("new_customer") and "master.customer.create" not in codes_for(
            _actor(request)
        ):
            raise PermissionDenied()
        item = get_object_or_404(InboxItem, pk=pk)
        project = services.convert_inbox(_actor(request), item, data, request=request)
        return _detail(request, project.pk, status.HTTP_201_CREATED)


# Dispatch -----------------------------------------------------------------------


@extend_schema_view(
    get=extend_schema(operation_id="soilRigsList"),
    post=extend_schema(
        operation_id="soilRigsCreate",
        request=s.SoilRigSerializer,
        responses={201: s.SoilRigSerializer},
    ),
)
class RigListView(_SoilView, ListAPIView[Rig]):
    """All rigs for soil viewers; a driller (relief included, D-138 c) reads the
    active ones, to switch rigs on the route."""

    serializer_class = s.SoilRigSerializer
    pagination_class = None

    def get_permissions(self) -> list[Any]:
        if self.request.method == "POST":
            return [_DISPATCH()]
        return [_RIGS_READ()]

    def get_queryset(self) -> QuerySet[Rig]:
        rigs = Rig.objects.select_related("driller")
        if "lab.soil.view" not in codes_for(_actor(self.request)):
            rigs = rigs.filter(is_active=True)
        return rigs

    def post(self, request: Request) -> Response:
        data = _validated(s.SoilRigSerializer, request.data)
        rig = dispatch.save_rig(_actor(request), data, request=request)
        return Response(s.SoilRigSerializer(rig).data, status=status.HTTP_201_CREATED)


class RigDetailView(_SoilView):
    permission_classes = [_DISPATCH]

    @extend_schema(
        operation_id="soilRigsPartialUpdate",
        request=s.SoilRigSerializer,
        responses={200: s.SoilRigSerializer},
    )
    def patch(self, request: Request, pk: int) -> Response:
        rig = get_object_or_404(Rig, pk=pk)
        data = _validated(s.SoilRigSerializer, request.data, partial=True)
        rig = dispatch.save_rig(_actor(request), data, rig, request=request)
        return Response(s.SoilRigSerializer(rig).data)


class DrillerListView(_SoilView):
    """The people who may drive a rig, for the rigs screen (D-138 b)."""

    permission_classes = [_DISPATCH]

    @extend_schema(
        operation_id="soilDrillersList",
        responses={200: s.SoilPersonSerializer(many=True)},
    )
    def get(self, request: Request) -> Response:
        return Response(s.SoilPersonSerializer(dispatch.drillers(), many=True).data)


class EngineerListView(_SoilView):
    """The people who may go with a rig as a stop's engineer (D-140 #1)."""

    permission_classes = [_DISPATCH]

    @extend_schema(
        operation_id="soilEngineersList",
        responses={200: s.SoilPersonSerializer(many=True)},
    )
    def get(self, request: Request) -> Response:
        return Response(s.SoilPersonSerializer(dispatch.engineers(), many=True).data)


def _board(day: datetime.date) -> Response:
    return Response(s.SoilBoardSerializer(dispatch.get_day(day)).data)


class BoardView(_SoilView):
    @extend_schema(
        operation_id="soilDispatchBoard", responses={200: s.SoilBoardSerializer}
    )
    def get(self, request: Request, day: datetime.date) -> Response:
        return _board(day)


class BoardApproveView(_SoilView):
    permission_classes = [_DISPATCH]

    @extend_schema(
        operation_id="soilDispatchApprove",
        request=None,
        responses={200: s.SoilBoardSerializer},
    )
    def post(self, request: Request, day: datetime.date) -> Response:
        dispatch.approve(_actor(request), dispatch.get_day(day), request=request)
        return _board(day)


def _lane(pk: int) -> Lane:
    return get_object_or_404(Lane.objects.select_related("day", "rig"), pk=pk)


def _stop(pk: int) -> Stop:
    return get_object_or_404(Stop, pk=pk)


def _stop_board(stop: Stop) -> Response:
    stop.refresh_from_db()
    day = stop.lane.day.day if stop.lane else dispatch.tomorrow()
    return _board(day)


class LaneOffView(_SoilView):
    permission_classes = [_DISPATCH]

    @extend_schema(
        operation_id="soilLaneOff",
        request=s.SoilLaneOffSerializer,
        responses={200: s.SoilBoardSerializer},
    )
    def post(self, request: Request, pk: int) -> Response:
        data = _validated(s.SoilLaneOffSerializer, request.data)
        lane = dispatch.set_lane_off(
            _actor(request), _lane(pk), data["off"], request=request
        )
        return _board(lane.day.day)


class LaneStopsView(_SoilView):
    permission_classes = [_DISPATCH]

    @extend_schema(
        operation_id="soilStopsAdd",
        request=s.SoilAddStopSerializer,
        responses={201: s.SoilBoardSerializer},
    )
    def post(self, request: Request, pk: int) -> Response:
        data = _validated(s.SoilAddStopSerializer, request.data)
        lane = _lane(pk)
        dispatch.add_stop(_actor(request), lane, data, request=request)
        response = _board(lane.day.day)
        response.status_code = status.HTTP_201_CREATED
        return response


class StopDetailView(_SoilView):
    permission_classes = [_DISPATCH]

    @extend_schema(
        operation_id="soilStopsPartialUpdate",
        request=s.SoilStopUpdateSerializer,
        responses={200: s.SoilBoardSerializer},
    )
    def patch(self, request: Request, pk: int) -> Response:
        data = _validated(s.SoilStopUpdateSerializer, request.data, partial=True)
        stop = dispatch.update_stop(_actor(request), _stop(pk), data, request=request)
        return _stop_board(stop)


class StopMoveView(_SoilView):
    permission_classes = [_DISPATCH]

    @extend_schema(
        operation_id="soilStopsMove",
        request=s.SoilMoveStopSerializer,
        responses={200: s.SoilBoardSerializer},
    )
    def post(self, request: Request, pk: int) -> Response:
        data = _validated(s.SoilMoveStopSerializer, request.data)
        stop = dispatch.move_stop(
            _actor(request),
            _stop(pk),
            data["lane"],
            data.get("position"),
            request=request,
        )
        return _stop_board(stop)


class StopSwapView(_SoilView):
    permission_classes = [_DISPATCH]

    @extend_schema(
        operation_id="soilStopsSwap",
        request=s.SoilSwapSerializer,
        responses={200: s.SoilBoardSerializer},
    )
    def post(self, request: Request, pk: int) -> Response:
        data = _validated(s.SoilSwapSerializer, request.data)
        stop = dispatch.swap_stop(
            _actor(request),
            _stop(pk),
            data["soil_project"],
            data["reason"],
            request=request,
        )
        return _stop_board(stop)


class StopRemoveView(_SoilView):
    permission_classes = [_DISPATCH]

    @extend_schema(
        operation_id="soilStopsRemove",
        request=s.SoilReasonSerializer,
        responses={200: s.SoilBoardSerializer},
    )
    def post(self, request: Request, pk: int) -> Response:
        data = _validated(s.SoilReasonSerializer, request.data)
        stop = _stop(pk)
        day = stop.lane.day.day if stop.lane else dispatch.tomorrow()
        dispatch.remove_stop(_actor(request), stop, data["reason"], request=request)
        return _board(day)


class StopPlaceView(_SoilView):
    permission_classes = [_DISPATCH]

    @extend_schema(
        operation_id="soilStopsPlace",
        request=s.SoilPlaceSerializer,
        responses={200: s.SoilBoardSerializer},
    )
    def post(self, request: Request, pk: int) -> Response:
        data = _validated(s.SoilPlaceSerializer, request.data)
        stop = dispatch.place_waiting(
            _actor(request), _stop(pk), data["lane"], request=request
        )
        return _stop_board(stop)


# Field --------------------------------------------------------------------------


@method_decorator(never_cache, name="dispatch")
class _FieldView(APIView):
    permission_classes = [_DRILL]


class RouteView(_FieldView):
    @extend_schema(
        operation_id="soilFieldRoute",
        parameters=[s.SoilRouteFilterSerializer],
        responses={200: s.SoilRouteSerializer},
    )
    def get(self, request: Request) -> Response:
        wanted = _validated(s.SoilRouteFilterSerializer, request.query_params)
        day = wanted.get("date") or timezone.localdate()
        board, lane = field.route(_actor(request), day, wanted.get("rig"))
        stops = (
            lane.stops.select_related(
                "soil_project__customer", "soil_project__plot", "engineer"
            ).order_by("position", "pk")
            if lane
            else []
        )
        body = {"day": board.day, "rig": lane.rig if lane else None, "stops": stops}
        return Response(s.SoilRouteSerializer(body).data)


def _log_response(log: BoreholeLog, code: int = status.HTTP_200_OK) -> Response:
    log = BoreholeLog.objects.select_related("soil_project__customer").get(pk=log.pk)
    return Response(s.SoilLogSerializer(log).data, status=code)


class ArrivedView(_FieldView):
    @extend_schema(
        operation_id="soilFieldArrived",
        request=None,
        responses={200: s.SoilLogSerializer},
    )
    def post(self, request: Request, pk: int) -> Response:
        log = field.arrived(
            _actor(request),
            _stop(pk),
            idempotency.client_uuid_from(request),
            request=request,
        )
        return _log_response(log)


class ProblemView(_FieldView):
    @extend_schema(
        operation_id="soilFieldProblem",
        request=s.SoilProblemSerializer,
        responses={200: s.SoilLogSerializer},
    )
    def post(self, request: Request, pk: int) -> Response:
        data = _validated(s.SoilProblemSerializer, request.data)
        log = field.problem(
            _actor(request),
            _stop(pk),
            data["reason"],
            data.get("note", ""),
            idempotency.client_uuid_from(request),
            request=request,
        )
        return _log_response(log)


def _log(pk: int) -> BoreholeLog:
    return get_object_or_404(BoreholeLog, pk=pk)


@extend_schema_view(
    get=extend_schema(operation_id="soilLogsRetrieve"),
    patch=extend_schema(operation_id="soilLogsPartialUpdate"),
)
class LogView(_FieldView):
    def get_permissions(self) -> list[Any]:
        if self.request.method == "GET":
            return [_FIELD_READ()]
        return [*super().get_permissions()]

    @extend_schema(responses={200: s.SoilLogSerializer})
    def get(self, request: Request, pk: int) -> Response:
        return _log_response(_log(pk))

    @extend_schema(
        request=s.SoilLogUpdateSerializer, responses={200: s.SoilLogSerializer}
    )
    def patch(self, request: Request, pk: int) -> Response:
        data = _validated(s.SoilLogUpdateSerializer, request.data, partial=True)
        log = field.update_log(_actor(request), _log(pk), data, request=request)
        return _log_response(log)


class LogPhotosView(_FieldView):
    @extend_schema(
        operation_id="soilLogsPhotoAdd",
        request=s.SoilPhotoWriteSerializer,
        responses={201: s.SoilLogSerializer},
    )
    def post(self, request: Request, pk: int) -> Response:
        data = _validated(s.SoilPhotoWriteSerializer, request.data)
        log = _log(pk)
        field.add_photo(
            _actor(request),
            log,
            data["slot"],
            data["file"],
            borehole=data.get("borehole", ""),
            client_uuid=idempotency.client_uuid_from(request),
            request=request,
        )
        return _log_response(log, status.HTTP_201_CREATED)


class LogPhotoDownloadView(_FieldView):
    permission_classes = [_FIELD_READ]

    @extend_schema(
        operation_id="soilLogsPhotoDownload",
        responses={
            (200, "application/octet-stream"): OpenApiResponse(
                response=OpenApiTypes.BINARY
            )
        },
    )
    def get(self, request: Request, pk: int, photo: int) -> FileResponse:
        found = get_object_or_404(
            SitePhoto.objects.select_related("file"), pk=photo, log_id=pk
        )
        return files.stream_file(found.file, inline=True)


class LogBoreholesView(_FieldView):
    @extend_schema(
        operation_id="soilLogsBoreholes",
        request=s.SoilBoreholesWriteSerializer,
        responses={200: s.SoilLogSerializer},
    )
    def put(self, request: Request, pk: int) -> Response:
        data = _validated(s.SoilBoreholesWriteSerializer, request.data)
        log = field.save_boreholes(
            _actor(request),
            _log(pk),
            data["boreholes"],
            idempotency.client_uuid_from(request),
            request=request,
        )
        return _log_response(log)


class LogSubmitView(_FieldView):
    @extend_schema(
        operation_id="soilLogsSubmit",
        request=None,
        responses={200: s.SoilLogSerializer},
    )
    def post(self, request: Request, pk: int) -> Response:
        log = field.submit(
            _actor(request),
            _log(pk),
            idempotency.client_uuid_from(request),
            request=request,
        )
        return _log_response(log)
