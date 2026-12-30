"""Settlement calculations API (under /api/v1/settlement/), P7-T02.

Reading needs `lab.soil.view`; anything that computes or changes needs
`lab.soil.calculate` (the old `canCalc`: reviewers and managers).
"""

import io
from typing import Any, cast

from django.db.models import QuerySet
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import status
from rest_framework.generics import ListAPIView
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.serializers import Serializer
from rest_framework.views import APIView

from apps.access.checks import requires, requires_to_write
from apps.accounts.models import User
from apps.core import files
from apps.settlement import services
from apps.settlement.models import CalculationSet, Footing, SetFile

from .serializers import (
    AttachFileSerializer,
    CalculationSetRowSerializer,
    CalculationSetSerializer,
    ComputeResultSerializer,
    ComputeSerializer,
    FootingSerializer,
    SetCreateSerializer,
    SetFilterSerializer,
    SetWriteSerializer,
    SizeSerializer,
)

_VIEW = requires("lab.soil.view")
_CALCULATE = requires("lab.soil.calculate")
_WRITE = requires_to_write("lab.soil.calculate")
XLSX = files.XLSX_CONTENT_TYPE


def _actor(request: Request) -> User:
    return cast("User", request.user)


def _validated(
    serializer_class: type[Serializer[Any]], data: Any, *, partial: bool = False
) -> dict[str, Any]:
    serializer = serializer_class(data=data, partial=partial)
    serializer.is_valid(raise_exception=True)
    return dict(serializer.validated_data)


def _sets() -> QuerySet[CalculationSet]:
    return CalculationSet.objects.prefetch_related("footings", "files__file")


def _set(pk: int) -> CalculationSet:
    return get_object_or_404(_sets(), pk=pk)


def _footing(pk: int, footing_pk: int) -> Footing:
    found = Footing.objects.select_related("calc_set")
    return get_object_or_404(found, pk=footing_pk, calc_set_id=pk)


def _respond(pk: int, code: int = status.HTTP_200_OK) -> Response:
    return Response(CalculationSetSerializer(_set(pk)).data, status=code)


@method_decorator(never_cache, name="dispatch")
class _SettlementView(APIView):
    """Client data: never cached."""

    permission_classes = [_VIEW, _WRITE]


class ComputeView(_SettlementView):
    """A preview: computes footings without saving anything."""

    permission_classes = [_CALCULATE]

    @extend_schema(
        operation_id="settlementCompute",
        request=ComputeSerializer,
        responses={200: ComputeResultSerializer},
    )
    def post(self, request: Request) -> Response:
        wanted = _validated(ComputeSerializer, request.data)
        inputs = services.SetInputs.of(wanted)
        results = [
            services.compute(inputs, size["width"], size["length"])
            for size in wanted["footings"]
        ]
        return Response({"footings": results})


@extend_schema_view(
    get=extend_schema(
        operation_id="settlementSetsList", parameters=[SetFilterSerializer]
    ),
    post=extend_schema(
        operation_id="settlementSetsCreate",
        request=SetCreateSerializer,
        responses={201: CalculationSetSerializer},
    ),
)
class SetListView(_SettlementView, ListAPIView[CalculationSet]):
    serializer_class = CalculationSetRowSerializer

    def get_queryset(self) -> QuerySet[CalculationSet]:
        wanted = _validated(SetFilterSerializer, self.request.query_params)
        found = CalculationSet.objects.all()
        if wanted.get("reference"):
            found = found.filter(reference__iexact=wanted["reference"].strip())
        return found

    def post(self, request: Request) -> Response:
        values = _validated(SetCreateSerializer, request.data)
        created = services.create_set(_actor(request), values, request=request)
        return _respond(created.pk, status.HTTP_201_CREATED)


@extend_schema_view(
    get=extend_schema(
        operation_id="settlementSetsRetrieve",
        responses={200: CalculationSetSerializer},
    ),
    patch=extend_schema(
        operation_id="settlementSetsPartialUpdate",
        request=SetWriteSerializer,
        responses={200: CalculationSetSerializer},
    ),
    delete=extend_schema(operation_id="settlementSetsDestroy", responses={204: None}),
)
class SetDetailView(_SettlementView):
    def get(self, request: Request, pk: int) -> Response:
        return _respond(pk)

    def patch(self, request: Request, pk: int) -> Response:
        calc_set = _set(pk)
        values = _validated(SetWriteSerializer, request.data, partial=True)
        services.update_set(_actor(request), calc_set, values, request=request)
        return _respond(pk)

    def delete(self, request: Request, pk: int) -> Response:
        services.delete_set(_actor(request), _set(pk), request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class FootingListView(_SettlementView):
    @extend_schema(
        operation_id="settlementFootingsCreate",
        request=SizeSerializer,
        responses={201: FootingSerializer},
    )
    def post(self, request: Request, pk: int) -> Response:
        calc_set = _set(pk)
        size = _validated(SizeSerializer, request.data)
        footing = services.add_footing(
            _actor(request), calc_set, size["width"], size["length"], request=request
        )
        return Response(
            FootingSerializer(_footing(pk, footing.pk)).data,
            status=status.HTTP_201_CREATED,
        )


@extend_schema_view(
    patch=extend_schema(
        operation_id="settlementFootingsUpdate",
        request=SizeSerializer,
        responses={200: FootingSerializer},
    ),
    delete=extend_schema(
        operation_id="settlementFootingsDestroy", responses={204: None}
    ),
)
class FootingDetailView(_SettlementView):
    def patch(self, request: Request, pk: int, footing_pk: int) -> Response:
        footing = _footing(pk, footing_pk)
        size = _validated(SizeSerializer, request.data)
        services.update_footing(
            _actor(request), footing, size["width"], size["length"], request=request
        )
        return Response(FootingSerializer(_footing(pk, footing_pk)).data)

    def delete(self, request: Request, pk: int, footing_pk: int) -> Response:
        services.delete_footing(
            _actor(request), _footing(pk, footing_pk), request=request
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class WorkbookView(_SettlementView):
    """The company's workbook for one footing, filled and streamed (not stored)."""

    @extend_schema(
        operation_id="settlementFootingsWorkbook",
        responses={
            (200, XLSX): OpenApiTypes.BINARY,
            409: OpenApiResponse(
                description="no_workbook, header_not_english or an input error code"
            ),
        },
    )
    def get(self, request: Request, pk: int, footing_pk: int) -> FileResponse:
        footing = _footing(pk, footing_pk)
        name, data = services.filled_workbook(footing.calc_set, footing)
        response = FileResponse(
            io.BytesIO(data), as_attachment=True, filename=name, content_type=XLSX
        )
        response["Content-Length"] = str(len(data))
        response["X-Content-Type-Options"] = "nosniff"
        response["Cache-Control"] = "private, no-store"
        return response


class SetFileListView(_SettlementView):
    @extend_schema(
        operation_id="settlementFilesCreate",
        request=AttachFileSerializer,
        responses={201: CalculationSetSerializer},
    )
    def post(self, request: Request, pk: int) -> Response:
        calc_set = _set(pk)
        wanted = _validated(AttachFileSerializer, request.data)
        services.attach_file(_actor(request), calc_set, wanted["file"], request=request)
        return _respond(pk, status.HTTP_201_CREATED)


@extend_schema_view(
    get=extend_schema(
        operation_id="settlementFilesDownload",
        responses={(200, XLSX): OpenApiTypes.BINARY},
    ),
    delete=extend_schema(operation_id="settlementFilesDestroy", responses={204: None}),
)
class SetFileDetailView(_SettlementView):
    def _attached(self, pk: int, file_pk: int) -> SetFile:
        found = SetFile.objects.select_related("file", "calc_set")
        return get_object_or_404(found, pk=file_pk, calc_set_id=pk)

    def get(self, request: Request, pk: int, file_pk: int) -> FileResponse:
        attached = self._attached(pk, file_pk)
        return files.stream_file(attached.file, filename=attached.name)

    def delete(self, request: Request, pk: int, file_pk: int) -> Response:
        services.remove_file(
            _actor(request), self._attached(pk, file_pk), request=request
        )
        return Response(status=status.HTTP_204_NO_CONTENT)
