"""The level-receipts API (under /api/v1/receipts/; Phase 8, D-143 #3).

Reading needs one of `lab.receipts.view`, `.register`, `.manage` or
`lab.final_approve`; a technician (`lab.receipts.perform`) reads only their
own visits. Registering needs `lab.receipts.register`; the board, the summary
confirmation, the decision and the past projects need `lab.receipts.manage`;
final approval and return need `lab.final_approve`. Payment is shown only to
holders of `lab.money.view`.
"""

from collections.abc import Callable
from pathlib import Path
from typing import Any, TypeVar, cast

from django.db.models import Q, QuerySet
from django.http import FileResponse, Http404
from django.http.response import HttpResponseBase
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

from apps.access.checks import codes_for, requires, requires_any
from apps.accounts.models import User
from apps.core import files, idempotency
from apps.core.text import to_latin_digits

from .. import services
from ..models import LevelReceipt, PastSummary
from ..services import FINAL, MANAGE, MONEY, PERFORM, READERS, REGISTER
from . import serializers as s

_READ = requires_any(*READERS)
_READ_OR_PERFORM = requires_any(*READERS, PERFORM)
_REGISTER = requires(REGISTER)
_MANAGE = requires(MANAGE)
_PERFORM = requires(PERFORM)
_FINAL = requires(FINAL)
_PAST_READ = requires_any(REGISTER, MANAGE, FINAL)
_LOOKUP = requires_any(REGISTER, MANAGE)
_PAY = requires(MONEY)

ASSET_DIR = Path(__file__).resolve().parent.parent / "assets"


def _actor(request: Request) -> User:
    return cast("User", request.user)


def _validated(serializer_class: type[Serializer[Any]], data: Any) -> dict[str, Any]:
    serializer = serializer_class(data=data)
    serializer.is_valid(raise_exception=True)
    return dict(serializer.validated_data)


def _context(request: Request, **extra: Any) -> dict[str, Any]:
    codes = codes_for(_actor(request))
    return {
        "money": MONEY in codes,
        "log": not codes.isdisjoint({MANAGE, FINAL}),
        **extra,
    }


def _receipts() -> QuerySet[LevelReceipt]:
    return LevelReceipt.objects.select_related("technician")


def _readable(request: Request, pk: int) -> LevelReceipt:
    """The request, if the user may read it; a technician only their own."""
    receipt = get_object_or_404(
        _receipts().select_related(
            "visit__by", "decided_by", "approved_by", "past_summary"
        ),
        pk=pk,
    )
    if not services.may_read(_actor(request), receipt):
        raise Http404
    return receipt


def _detail(request: Request, receipt: LevelReceipt, code: int = 200) -> Response:
    fresh = _readable(request, receipt.pk)
    body = s.ReceiptDetailSerializer(fresh, context=_context(request)).data
    return Response(body, status=code)


@method_decorator(never_cache, name="dispatch")
class _View(APIView):
    permission_classes = [_READ]


# Requests -----------------------------------------------------------------------------


@extend_schema_view(
    get=extend_schema(
        operation_id="receiptsList", parameters=[s.ReceiptFilterSerializer]
    ),
    post=extend_schema(
        operation_id="receiptsCreate",
        request=s.ReceiptCreateSerializer,
        responses={201: s.ReceiptDetailSerializer, 200: s.ReceiptDetailSerializer},
    ),
)
class ReceiptListView(_View, ListAPIView[LevelReceipt]):
    serializer_class = s.ReceiptSerializer

    def get_permissions(self) -> list[Any]:
        if self.request.method == "POST":
            return [_REGISTER()]
        return [_READ()]

    def get_serializer_context(self) -> dict[str, Any]:
        return {**super().get_serializer_context(), **_context(self.request)}

    def get_queryset(self) -> QuerySet[LevelReceipt]:
        wanted = _validated(s.ReceiptFilterSerializer, self.request.query_params)
        rows = _receipts()
        if "state" in wanted:
            rows = rows.filter(state=wanted["state"])
        if "day" in wanted:
            rows = rows.filter(visit_date=wanted["day"])
        if "technician" in wanted:
            rows = rows.filter(technician_id=wanted["technician"])
        if wanted.get("is_trial") is not None:
            rows = rows.filter(is_trial=wanted["is_trial"])
        return search(rows, wanted.get("q", ""))

    def post(self, request: Request) -> Response:
        data = _validated(s.ReceiptCreateSerializer, request.data)
        data["source"] = data.pop("summary_source")
        if MONEY not in codes_for(_actor(request)):
            data.pop("pay_status", None)
        receipt, created = services.register(
            _actor(request),
            data,
            client_uuid=idempotency.client_uuid_from(request),
            request=request,
        )
        return _detail(request, receipt, 201 if created else 200)


def search(rows: QuerySet[LevelReceipt], query: str) -> QuerySet[LevelReceipt]:
    """rcvFind: numbers (RC, MGDL, MG digits), phone, client, district, «قطعة N»."""
    text = to_latin_digits(query).strip()
    if not text:
        return rows
    if text.startswith(("قطعة", "قطعه")):
        plot = text[4:].strip()
        return rows.filter(plot_number=plot) if plot else rows
    return rows.filter(
        Q(number__icontains=text)
        | Q(letter_number__icontains=text)
        | Q(mg__icontains=text)
        | Q(phone__icontains=text)
        | Q(client_name__icontains=text)
        | Q(district__icontains=text)
    )


class ReceiptDetailView(_View):
    def get_permissions(self) -> list[Any]:
        if self.request.method == "PATCH":
            return [_REGISTER()]
        return [_READ_OR_PERFORM()]

    @extend_schema(
        operation_id="receiptsRetrieve", responses={200: s.ReceiptDetailSerializer}
    )
    def get(self, request: Request, pk: int) -> Response:
        return _detail(request, _readable(request, pk))

    @extend_schema(
        operation_id="receiptsUpdate",
        request=s.ReceiptUpdateSerializer,
        responses={200: s.ReceiptDetailSerializer},
    )
    def patch(self, request: Request, pk: int) -> Response:
        receipt = get_object_or_404(LevelReceipt, pk=pk)
        data = _validated(s.ReceiptUpdateSerializer, request.data)
        services.update(_actor(request), receipt, data, request=request)
        return _detail(request, receipt)


_F = TypeVar("_F", bound=Callable[..., Any])


def _action(operation_id: str, request_serializer: Any = None) -> Callable[[_F], _F]:
    """The schema of an action's POST: it answers with the request."""
    return extend_schema(
        operation_id=operation_id,
        request=request_serializer,
        responses={200: s.ReceiptDetailSerializer},
    )


class ConfirmSummaryView(_View):
    permission_classes = [_MANAGE]

    @_action("receiptsConfirmSummary")
    def post(self, request: Request, pk: int) -> Response:
        receipt = get_object_or_404(LevelReceipt, pk=pk)
        services.confirm_summary(_actor(request), receipt, request=request)
        return _detail(request, receipt)


class AssignView(_View):
    permission_classes = [_MANAGE]

    @_action("receiptsAssign", s.AssignSerializer)
    def post(self, request: Request, pk: int) -> Response:
        receipt = get_object_or_404(LevelReceipt, pk=pk)
        data = _validated(s.AssignSerializer, request.data)
        technician = None
        if data["technician"] is not None:
            technician = User.objects.filter(pk=data["technician"]).first()
            if technician is None:
                raise Http404
        services.assign(_actor(request), receipt, technician, request=request)
        return _detail(request, receipt)


class ScheduleView(_View):
    permission_classes = [_MANAGE]

    @_action("receiptsSchedule", s.ScheduleSerializer)
    def post(self, request: Request, pk: int) -> Response:
        receipt = get_object_or_404(LevelReceipt, pk=pk)
        data = _validated(s.ScheduleSerializer, request.data)
        services.schedule(
            _actor(request),
            receipt,
            day=data.get("day"),
            today_reason=data.get("today_reason", ""),
            urgent=data.get("urgent"),
            request=request,
        )
        return _detail(request, receipt)


class SwitchBaseView(_View):
    permission_classes = [_MANAGE]

    @_action("receiptsSwitchBase")
    def post(self, request: Request, pk: int) -> Response:
        receipt = get_object_or_404(LevelReceipt, pk=pk)
        services.switch_base(_actor(request), receipt, request=request)
        return _detail(request, receipt)


class DecideView(_View):
    permission_classes = [_MANAGE]

    @_action("receiptsDecide", s.DecideSerializer)
    def post(self, request: Request, pk: int) -> Response:
        receipt = get_object_or_404(LevelReceipt, pk=pk)
        data = _validated(s.DecideSerializer, request.data)
        services.decide(
            _actor(request),
            receipt,
            data["decision"],
            reason=data.get("reason", ""),
            letter_text=data.get("letter_text", ""),
            request=request,
        )
        return _detail(request, receipt)


class ApproveView(_View):
    permission_classes = [_FINAL]

    @_action("receiptsApprove")
    def post(self, request: Request, pk: int) -> Response:
        receipt = get_object_or_404(LevelReceipt, pk=pk)
        services.approve(_actor(request), receipt, request=request)
        return _detail(request, receipt)


class ReturnView(_View):
    permission_classes = [_FINAL]

    @_action("receiptsReturn", s.ReasonSerializer)
    def post(self, request: Request, pk: int) -> Response:
        receipt = get_object_or_404(LevelReceipt, pk=pk)
        data = _validated(s.ReasonSerializer, request.data)
        services.return_to_distributor(
            _actor(request), receipt, data["reason"], request=request
        )
        return _detail(request, receipt)


class PaymentView(_View):
    permission_classes = [_PAY]

    @_action("receiptsPayment", s.PaymentSerializer)
    def post(self, request: Request, pk: int) -> Response:
        receipt = get_object_or_404(LevelReceipt, pk=pk)
        data = _validated(s.PaymentSerializer, request.data)
        services.set_payment(
            _actor(request), receipt, data["pay_status"], request=request
        )
        return _detail(request, receipt)


class RecheckView(_View):
    permission_classes = [_REGISTER]

    @extend_schema(
        operation_id="receiptsRecheck",
        request=None,
        responses={201: s.ReceiptDetailSerializer},
    )
    def post(self, request: Request, pk: int) -> Response:
        receipt = get_object_or_404(LevelReceipt, pk=pk)
        child = services.recheck(_actor(request), receipt, request=request)
        return _detail(request, child, status.HTTP_201_CREATED)


class NotesView(_View):
    permission_classes = [_READ_OR_PERFORM]

    @extend_schema(
        operation_id="receiptsNotesList",
        responses={200: s.ReceiptNoteSerializer(many=True)},
    )
    def get(self, request: Request, pk: int) -> Response:
        receipt = _readable(request, pk)
        notes = receipt.notes.select_related("author")
        return Response(s.ReceiptNoteSerializer(notes, many=True).data)

    @extend_schema(
        operation_id="receiptsNotesCreate",
        request=s.NoteWriteSerializer,
        responses={201: s.ReceiptNoteSerializer, 200: s.ReceiptNoteSerializer},
    )
    def post(self, request: Request, pk: int) -> Response:
        receipt = _readable(request, pk)
        data = _validated(s.NoteWriteSerializer, request.data)
        note = services.add_note(
            _actor(request),
            receipt,
            data["text"],
            client_uuid=idempotency.client_uuid_from(request),
            request=request,
        )
        return Response(s.ReceiptNoteSerializer(note).data, status=201)


class LetterView(_View):
    @extend_schema(operation_id="receiptsLetter", responses={200: s.LetterSerializer})
    def get(self, request: Request, pk: int) -> Response:
        receipt = _readable(request, pk)
        return Response(s.LetterSerializer(services.letter(receipt)).data)


_IMAGE = {(200, "image/*"): OpenApiTypes.BINARY}


class PhotoImageView(_View):
    permission_classes = [_READ_OR_PERFORM]

    @extend_schema(operation_id="receiptsPhotoImage", responses=_IMAGE)
    def get(self, request: Request, pk: int, slot: str) -> HttpResponseBase:
        receipt = _readable(request, pk)
        photo = get_object_or_404(receipt.photos.select_related("file"), slot=slot)
        return files.stream_file(photo.file, inline=True)


class ExternalFileView(_View):
    permission_classes = [_READ_OR_PERFORM]

    @extend_schema(
        operation_id="receiptsExternalFile",
        responses={(200, "application/octet-stream"): OpenApiTypes.BINARY},
    )
    def get(self, request: Request, pk: int) -> HttpResponseBase:
        receipt = _readable(request, pk)
        if receipt.external_file is None:
            raise Http404
        return files.stream_file(receipt.external_file, inline=True)


# The technician -----------------------------------------------------------------------


class MyVisitsView(_View):
    permission_classes = [_PERFORM]

    @extend_schema(
        operation_id="receiptsMine",
        responses={200: s.ReceiptDetailSerializer(many=True)},
    )
    def get(self, request: Request) -> Response:
        rows = services.my_visits(_actor(request))
        context = {**_context(request), "money": False}
        return Response(
            s.ReceiptDetailSerializer(rows, many=True, context=context).data
        )


class PhotoView(_View):
    permission_classes = [_PERFORM]

    @extend_schema(
        operation_id="receiptsPhotosCreate",
        request=s.PhotoWriteSerializer,
        responses={201: s.ReceiptPhotoSerializer},
    )
    def post(self, request: Request, pk: int) -> Response:
        receipt = get_object_or_404(LevelReceipt, pk=pk)
        data = _validated(s.PhotoWriteSerializer, request.data)
        photo = services.add_photo(
            _actor(request),
            receipt,
            data["slot"],
            data["file"],
            client_uuid=idempotency.client_uuid_from(request),
            request=request,
        )
        return Response(s.ReceiptPhotoSerializer(photo).data, status=201)


class VisitView(_View):
    permission_classes = [_PERFORM]

    @extend_schema(
        operation_id="receiptsVisit",
        request=s.VisitWriteSerializer,
        responses={200: s.ReceiptDetailSerializer},
    )
    def post(self, request: Request, pk: int) -> Response:
        receipt = get_object_or_404(LevelReceipt, pk=pk)
        data = _validated(s.VisitWriteSerializer, request.data)
        services.submit_visit(
            _actor(request),
            receipt,
            data,
            client_uuid=idempotency.client_uuid_from(request),
            request=request,
        )
        return _detail(request, receipt)


# The board ----------------------------------------------------------------------------


class TechnicianListView(_View):
    permission_classes = [_MANAGE]

    @extend_schema(
        operation_id="receiptsTechnicians",
        responses={200: s.TechnicianSerializer(many=True)},
    )
    def get(self, request: Request) -> Response:
        rows = [
            {"id": tech.pk, "name": services.who(tech)}
            for tech in services.technicians()
        ]
        return Response(s.TechnicianSerializer(rows, many=True).data)


class BoardView(_View):
    permission_classes = [_MANAGE]

    @extend_schema(operation_id="receiptsBoard", responses={200: s.BoardSerializer})
    def get(self, request: Request) -> Response:
        context = _context(request, suggestions=services.suggestions())
        return Response(s.BoardSerializer(services.board(), context=context).data)


class BoardApplyView(_View):
    permission_classes = [_MANAGE]

    @extend_schema(
        operation_id="receiptsBoardApply",
        request=s.ApplySerializer,
        responses={200: s.AppliedSerializer},
    )
    def post(self, request: Request) -> Response:
        data = _validated(s.ApplySerializer, request.data)
        count = services.apply_suggestions(
            _actor(request), day=data.get("day"), request=request
        )
        return Response({"assigned": count})


class FinalQueueView(_View):
    permission_classes = [_FINAL]

    @extend_schema(
        operation_id="receiptsFinal", responses={200: s.ReceiptSerializer(many=True)}
    )
    def get(self, request: Request) -> Response:
        rows = services.final_queue().select_related("technician")
        return Response(
            s.ReceiptSerializer(rows, many=True, context=_context(request)).data
        )


class LookupView(_View):
    permission_classes = [_LOOKUP]

    @extend_schema(
        operation_id="receiptsLookup",
        parameters=[s.LookupFilterSerializer],
        responses={200: s.LookupSerializer},
    )
    def get(self, request: Request) -> Response:
        wanted = _validated(s.LookupFilterSerializer, request.query_params)
        return Response(s.LookupSerializer(services.lookup(wanted["mg"])).data)


class AssetView(APIView):
    """The letterhead, signature and stamp of the letter (D-143 #2)."""

    permission_classes = [_READ]

    @extend_schema(
        operation_id="receiptsAsset",
        responses={**_IMAGE, 404: OpenApiResponse(description="Unknown asset")},
    )
    def get(self, request: Request, name: str) -> HttpResponseBase:
        found = services.ASSETS.get(name)
        if found is None:
            raise Http404
        filename, content_type = found
        response = FileResponse(
            (ASSET_DIR / filename).open("rb"), content_type=content_type
        )
        response["Cache-Control"] = "private, max-age=86400"
        return response


# Past projects (D-143 #5) -------------------------------------------------------------


@extend_schema_view(
    get=extend_schema(
        operation_id="receiptsPastList", parameters=[s.PastFilterSerializer]
    ),
    post=extend_schema(
        operation_id="receiptsPastCreate",
        request=s.PastSummarySerializer,
        responses={201: s.PastSummarySerializer},
    ),
)
class PastListView(_View, ListAPIView[PastSummary]):
    serializer_class = s.PastSummarySerializer

    def get_permissions(self) -> list[Any]:
        if self.request.method == "POST":
            return [_MANAGE()]
        return [_PAST_READ()]

    def get_queryset(self) -> QuerySet[PastSummary]:
        wanted = _validated(s.PastFilterSerializer, self.request.query_params)
        return services.search_past(wanted.get("q", ""))

    def post(self, request: Request) -> Response:
        data = _validated(s.PastSummarySerializer, request.data)
        past = services.save_past(_actor(request), data, request=request)
        return Response(s.PastSummarySerializer(past).data, status=201)


class PastDetailView(_View):
    def get_permissions(self) -> list[Any]:
        if self.request.method == "GET":
            return [_PAST_READ()]
        return [_MANAGE()]

    @extend_schema(
        operation_id="receiptsPastRetrieve", responses={200: s.PastSummarySerializer}
    )
    def get(self, request: Request, pk: int) -> Response:
        past = get_object_or_404(PastSummary, pk=pk)
        return Response(s.PastSummarySerializer(past).data)

    @extend_schema(
        operation_id="receiptsPastUpdate",
        request=s.PastSummarySerializer,
        responses={200: s.PastSummarySerializer},
    )
    def patch(self, request: Request, pk: int) -> Response:
        past = get_object_or_404(PastSummary, pk=pk)
        serializer = s.PastSummarySerializer(past, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        past = services.save_past(
            _actor(request), dict(serializer.validated_data), past, request=request
        )
        return Response(s.PastSummarySerializer(past).data)

    @extend_schema(operation_id="receiptsPastDelete", responses={204: None})
    def delete(self, request: Request, pk: int) -> Response:
        past = get_object_or_404(PastSummary, pk=pk)
        services.delete_past(_actor(request), past, request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)
