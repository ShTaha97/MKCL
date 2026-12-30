"""The compaction API (under /api/v1/compaction/; Phase 10).

Everything needs `lab.compaction.manage`, except reading (also
`lab.final_approve`) and the final approval (`lab.final_approve`). The entry
steps belong to the assigned technician. Money is shown only with
`lab.money.view`.
"""

from collections.abc import Callable
from typing import Any, TypeVar, cast

from django.db.models import Q, QuerySet
from django.http import Http404
from django.http.response import HttpResponseBase
from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework.generics import ListAPIView
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.serializers import Serializer
from rest_framework.views import APIView

from apps.access.checks import codes_for, requires, requires_any
from apps.accounts.models import User
from apps.core import files, idempotency
from apps.core.text import to_latin_digits

from .. import services
from ..models import (
    CompactionContract,
    CompactionPoint,
    CompactionRequest,
    PointPhoto,
    State,
)
from ..services import FINAL, MANAGE, MONEY, READERS
from . import serializers as s

_READ = requires_any(*READERS)
_MANAGE = requires(MANAGE)
_FINAL = requires(FINAL)

TAB_STATES: dict[str, tuple[str, ...]] = {
    "progress": (
        State.NEW,
        State.PAID,
        State.ASSIGNED,
        State.REVIEW,
        State.DECIDED,
    ),
    "issued": (State.APPROVED,),
    "board": (State.NEW, State.PAID, State.REVIEW),
    "final": (State.DECIDED,),
}


def _actor(request: Request) -> User:
    return cast("User", request.user)


def _validated(serializer_class: type[Serializer[Any]], data: Any) -> dict[str, Any]:
    serializer = serializer_class(data=data)
    serializer.is_valid(raise_exception=True)
    return dict(serializer.validated_data)


def _context(request: Request) -> dict[str, Any]:
    return {"money": MONEY in codes_for(_actor(request))}


def _requests() -> QuerySet[CompactionRequest]:
    return CompactionRequest.objects.select_related(
        "customer", "technician", "contract", "project"
    )


def _detail(request: Request, pk: int, code: int = 200) -> Response:
    row = get_object_or_404(
        _requests()
        .select_related("checked_by", "approved_by")
        .prefetch_related("points__photos", "events__actor"),
        pk=pk,
    )
    body = s.CompactionRequestDetailSerializer(row, context=_context(request)).data
    return Response(body, status=code)


@method_decorator(never_cache, name="dispatch")
class _View(APIView):
    permission_classes = [_MANAGE]


_F = TypeVar("_F", bound=Callable[..., Any])


def _action(operation_id: str, request_serializer: Any = None) -> Callable[[_F], _F]:
    return extend_schema(
        operation_id=operation_id,
        request=request_serializer,
        responses={200: s.CompactionRequestDetailSerializer},
    )


def search(
    rows: QuerySet[CompactionRequest], query: str
) -> QuerySet[CompactionRequest]:
    text = to_latin_digits(query).strip()
    if not text:
        return rows
    return rows.filter(
        Q(number__icontains=text)
        | Q(customer__name__icontains=text)
        | Q(customer__code__icontains=text)
        | Q(project_text__icontains=text)
        | Q(plot_number__icontains=text)
    )


# Requests -----------------------------------------------------------------------------


@extend_schema_view(
    get=extend_schema(
        operation_id="compactionList", parameters=[s.CompactionRequestFilterSerializer]
    ),
    post=extend_schema(
        operation_id="compactionCreate",
        request=s.CompactionRequestCreateSerializer,
        responses={
            201: s.CompactionRequestDetailSerializer,
            200: s.CompactionRequestDetailSerializer,
        },
    ),
)
class RequestListView(_View, ListAPIView[CompactionRequest]):
    serializer_class = s.CompactionRequestSerializer

    def get_permissions(self) -> list[Any]:
        if self.request.method == "POST":
            return [_MANAGE()]
        return [_READ()]

    def get_serializer_context(self) -> dict[str, Any]:
        return {**super().get_serializer_context(), **_context(self.request)}

    def get_queryset(self) -> QuerySet[CompactionRequest]:
        wanted = _validated(
            s.CompactionRequestFilterSerializer, self.request.query_params
        )
        rows = _requests().prefetch_related("points")
        if "tab" in wanted:
            rows = rows.filter(state__in=TAB_STATES[wanted["tab"]])
        if "state" in wanted:
            rows = rows.filter(state=wanted["state"])
        if "contract" in wanted:
            rows = rows.filter(contract_id=wanted["contract"])
        return search(rows, wanted.get("q", ""))

    def post(self, request: Request) -> Response:
        data = _validated(s.CompactionRequestCreateSerializer, request.data)
        row, created = services.register(
            _actor(request),
            data,
            client_uuid=idempotency.client_uuid_from(request),
            request=request,
        )
        return _detail(request, row.pk, 201 if created else 200)


class RequestDetailView(_View):
    permission_classes = [_READ]

    @extend_schema(
        operation_id="compactionRetrieve",
        responses={200: s.CompactionRequestDetailSerializer},
    )
    def get(self, request: Request, pk: int) -> Response:
        return _detail(request, pk)


class PaymentView(_View):
    @_action("compactionPayment", s.CompactionPaymentSerializer)
    def post(self, request: Request, pk: int) -> Response:
        row = get_object_or_404(CompactionRequest, pk=pk)
        data = _validated(s.CompactionPaymentSerializer, request.data)
        services.set_payment(_actor(request), row, data["pay_status"], request=request)
        return _detail(request, pk)


class AssignView(_View):
    @_action("compactionAssign", s.CompactionAssignSerializer)
    def post(self, request: Request, pk: int) -> Response:
        row = get_object_or_404(CompactionRequest, pk=pk)
        data = _validated(s.CompactionAssignSerializer, request.data)
        technician = User.objects.filter(pk=data["technician"]).first()
        if technician is None:
            raise Http404
        services.assign(
            _actor(request), row, technician, urgent=data["urgent"], request=request
        )
        return _detail(request, pk)


class EntryView(_View):
    @extend_schema(
        operation_id="compactionEntry",
        request=s.CompactionEntrySerializer,
        responses={200: s.CompactionRequestDetailSerializer},
    )
    def put(self, request: Request, pk: int) -> Response:
        row = get_object_or_404(CompactionRequest, pk=pk)
        data = _validated(s.CompactionEntrySerializer, request.data)
        services.save_entry(_actor(request), row, data, request=request)
        return _detail(request, pk)


class PointListView(_View):
    @extend_schema(
        operation_id="compactionPointsCreate",
        request=None,
        responses={201: s.CompactionRequestDetailSerializer},
    )
    def post(self, request: Request, pk: int) -> Response:
        row = get_object_or_404(CompactionRequest, pk=pk)
        services.add_point(_actor(request), row, request=request)
        return _detail(request, pk, 201)


class PointDetailView(_View):
    @extend_schema(
        operation_id="compactionPointsDelete",
        request=None,
        responses={200: s.CompactionRequestDetailSerializer},
    )
    def delete(self, request: Request, pk: int, point: int) -> Response:
        row = get_object_or_404(CompactionRequest, pk=pk)
        found = get_object_or_404(CompactionPoint, pk=point, request=row)
        services.delete_point(_actor(request), row, found)
        return _detail(request, pk)


class PhotoView(_View):
    @extend_schema(
        operation_id="compactionPhotosCreate",
        request=s.CompactionPhotoWriteSerializer,
        responses={201: s.CompactionRequestDetailSerializer},
    )
    def post(self, request: Request, pk: int, point: int) -> Response:
        row = get_object_or_404(CompactionRequest, pk=pk)
        found = get_object_or_404(CompactionPoint, pk=point, request=row)
        data = _validated(s.CompactionPhotoWriteSerializer, request.data)
        services.add_photo(
            _actor(request),
            row,
            found,
            data["file"],
            client_uuid=idempotency.client_uuid_from(request),
            request=request,
        )
        return _detail(request, pk, 201)


class PhotoDetailView(_View):
    @extend_schema(
        operation_id="compactionPhotosDelete",
        request=None,
        responses={200: s.CompactionRequestDetailSerializer},
    )
    def delete(self, request: Request, pk: int, photo: int) -> Response:
        row = get_object_or_404(CompactionRequest, pk=pk)
        found = get_object_or_404(PointPhoto, pk=photo, point__request=row)
        services.delete_photo(_actor(request), row, found)
        return _detail(request, pk)


class PhotoImageView(_View):
    permission_classes = [_READ]

    @extend_schema(
        operation_id="compactionPhotoImage",
        responses={(200, "image/*"): OpenApiTypes.BINARY},
    )
    def get(self, request: Request, pk: int, photo: int) -> HttpResponseBase:
        found = get_object_or_404(
            PointPhoto.objects.select_related("file"), pk=photo, point__request_id=pk
        )
        return files.stream_file(found.file, inline=True)


class SendView(_View):
    @_action("compactionSend")
    def post(self, request: Request, pk: int) -> Response:
        row = get_object_or_404(CompactionRequest, pk=pk)
        sent = services.send(
            _actor(request),
            row,
            client_uuid=idempotency.client_uuid_from(request),
            request=request,
        )
        return _detail(request, sent.pk)


class CheckView(_View):
    @_action("compactionCheck")
    def post(self, request: Request, pk: int) -> Response:
        row = get_object_or_404(CompactionRequest, pk=pk)
        services.check(_actor(request), row, request=request)
        return _detail(request, pk)


class ReturnView(_View):
    permission_classes = [_READ]

    @_action("compactionReturn", s.CompactionReasonSerializer)
    def post(self, request: Request, pk: int) -> Response:
        row = get_object_or_404(CompactionRequest, pk=pk)
        data = _validated(s.CompactionReasonSerializer, request.data)
        services.return_request(_actor(request), row, data["reason"], request=request)
        return _detail(request, pk)


class ApproveView(_View):
    permission_classes = [_FINAL]

    @_action("compactionApprove")
    def post(self, request: Request, pk: int) -> Response:
        row = get_object_or_404(CompactionRequest, pk=pk)
        services.approve(_actor(request), row, request=request)
        return _detail(request, pk)


class ReportView(_View):
    permission_classes = [_READ]

    @extend_schema(
        operation_id="compactionReport", responses={200: s.CompactionReportSerializer}
    )
    def get(self, request: Request, pk: int) -> Response:
        row = get_object_or_404(_requests(), pk=pk)
        return Response(s.CompactionReportSerializer(services.report(row)).data)


class MineView(_View):
    @extend_schema(
        operation_id="compactionMine",
        responses={200: s.CompactionRequestSerializer(many=True)},
    )
    def get(self, request: Request) -> Response:
        rows = services.my_tests(_actor(request)).prefetch_related("points")
        body = s.CompactionRequestSerializer(
            rows, many=True, context=_context(request)
        ).data
        return Response(body)


class FinalQueueView(_View):
    permission_classes = [_FINAL]

    @extend_schema(
        operation_id="compactionFinal",
        responses={200: s.CompactionRequestSerializer(many=True)},
    )
    def get(self, request: Request) -> Response:
        rows = services.final_queue().select_related("customer", "technician")
        body = s.CompactionRequestSerializer(
            rows, many=True, context=_context(request)
        ).data
        return Response(body)


class TechnicianListView(_View):
    @extend_schema(
        operation_id="compactionTechnicians",
        responses={200: s.CompactionTechnicianSerializer(many=True)},
    )
    def get(self, request: Request) -> Response:
        rows = [
            {"id": tech.pk, "name": services.who(tech)}
            for tech in services.technicians()
        ]
        return Response(s.CompactionTechnicianSerializer(rows, many=True).data)


# Contracts ----------------------------------------------------------------------------


def _contract(request: Request, pk: int, code: int = 200) -> Response:
    contract = get_object_or_404(
        CompactionContract.objects.select_related("customer", "receipt"), pk=pk
    )
    return Response(
        s.CompactionContractSerializer(contract, context=_context(request)).data,
        status=code,
    )


@extend_schema_view(
    get=extend_schema(operation_id="compactionContractsList"),
    post=extend_schema(
        operation_id="compactionContractsCreate",
        request=s.CompactionContractCreateSerializer,
        responses={
            201: s.CompactionContractSerializer,
            200: s.CompactionContractSerializer,
        },
    ),
)
class ContractListView(_View, ListAPIView[CompactionContract]):
    serializer_class = s.CompactionContractSerializer

    def get_serializer_context(self) -> dict[str, Any]:
        return {**super().get_serializer_context(), **_context(self.request)}

    def get_queryset(self) -> QuerySet[CompactionContract]:
        return CompactionContract.objects.select_related("customer", "receipt")

    def post(self, request: Request) -> Response:
        data = _validated(s.CompactionContractCreateSerializer, request.data)
        if MONEY not in codes_for(_actor(request)):
            for name in ("point_price", "value", "paid_amount"):
                data.pop(name, None)
        contract, created = services.create_contract(
            _actor(request),
            data,
            client_uuid=idempotency.client_uuid_from(request),
            request=request,
        )
        return _contract(request, contract.pk, 201 if created else 200)


class ContractDetailView(_View):
    @extend_schema(
        operation_id="compactionContractsRetrieve",
        responses={200: s.CompactionContractSerializer},
    )
    def get(self, request: Request, pk: int) -> Response:
        return _contract(request, pk)


class LinkReceiptView(_View):
    @extend_schema(
        operation_id="compactionContractsLinkReceipt",
        request=s.CompactionLinkReceiptSerializer,
        responses={200: s.CompactionContractSerializer},
    )
    def post(self, request: Request, pk: int) -> Response:
        from apps.receipts.models import LevelReceipt

        contract = get_object_or_404(CompactionContract, pk=pk)
        data = _validated(s.CompactionLinkReceiptSerializer, request.data)
        receipt = get_object_or_404(LevelReceipt, pk=data["receipt"])
        services.link_receipt(_actor(request), contract, receipt, request=request)
        return _contract(request, pk)
