"""The concrete API (under /api/v1/concrete/; Phase 11).

Reading needs any `lab.concrete.*` code or `lab.final_approve`. Each step
needs its stage's code: register, distribute, assign the receiver, open early
and review need `.manage`; execute `.pour`; deliver `.receive`; code and the
non-conformity `.code`; tank and extract `.store`; results and sending `.crush`
(or `.manage`); final approval `lab.final_approve`.
"""

from collections.abc import Callable
from typing import Any, TypeVar, cast

from django.db.models import Q, QuerySet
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

from apps.access.checks import requires, requires_any
from apps.accounts.models import User
from apps.core import files, idempotency
from apps.core.text import to_latin_digits

from .. import services
from ..models import Pour
from ..services import (
    CODE,
    CRUSH,
    FINAL,
    MANAGE,
    POUR,
    READERS,
    RECEIVE,
    STORE,
)
from . import serializers as s

_READ = requires_any(*READERS)
_MANAGE = requires(MANAGE)
_POUR = requires(POUR)
_RECEIVE = requires(RECEIVE)
_CODE = requires(CODE)
_STORE = requires(STORE)
_CRUSH = requires_any(CRUSH, MANAGE)
_FINAL = requires(FINAL)
_RETURN = requires_any(MANAGE, FINAL)
ROLES = {"pour": POUR, "receive": RECEIVE}


def _actor(request: Request) -> User:
    return cast("User", request.user)


def _validated(serializer_class: type[Serializer[Any]], data: Any) -> dict[str, Any]:
    serializer = serializer_class(data=data)
    serializer.is_valid(raise_exception=True)
    return dict(serializer.validated_data)


def _pour(pk: int) -> Pour:
    return get_object_or_404(Pour, pk=pk)


def _detail(pk: int) -> Any:
    fresh = get_object_or_404(
        services.pours().prefetch_related(
            "loads", "photos", "specimens__crushed_by", "reports__early_by"
        ),
        pk=pk,
    )
    return s.PourDetailSerializer(fresh).data


@method_decorator(never_cache, name="dispatch")
class _View(APIView):
    permission_classes = [_READ]


_F = TypeVar("_F", bound=Callable[..., Any])


def _action(operation_id: str, request_serializer: Any = None) -> Callable[[_F], _F]:
    return extend_schema(
        operation_id=operation_id,
        request=request_serializer,
        responses={200: s.PourDetailSerializer},
    )


def search(rows: QuerySet[Pour], query: str) -> QuerySet[Pour]:
    text = to_latin_digits(query).strip()
    if not text:
        return rows
    return rows.filter(
        Q(ref__icontains=text)
        | Q(code__icontains=text)
        | Q(customer__name__icontains=text)
        | Q(customer__code__icontains=text)
        | Q(project_text__icontains=text)
        | Q(pour_location__icontains=text)
    )


@extend_schema_view(
    get=extend_schema(
        operation_id="concretePoursList", parameters=[s.PourFilterSerializer]
    ),
    post=extend_schema(
        operation_id="concretePoursCreate",
        request=s.PourCreateSerializer,
        responses={201: s.PourDetailSerializer, 200: s.PourDetailSerializer},
    ),
)
class PourListView(_View, ListAPIView[Pour]):
    serializer_class = s.PourSerializer

    def get_permissions(self) -> list[Any]:
        if self.request.method == "POST":
            return [_MANAGE()]
        return [_READ()]

    def get_queryset(self) -> QuerySet[Pour]:
        wanted = _validated(s.PourFilterSerializer, self.request.query_params)
        rows = services.pours()
        if "state" in wanted:
            rows = rows.filter(state=wanted["state"])
        if wanted.get("is_trial") is not None:
            rows = rows.filter(is_trial=wanted["is_trial"])
        return search(rows, wanted.get("q", ""))

    def post(self, request: Request) -> Response:
        data = _validated(s.PourCreateSerializer, request.data)
        pour, created = services.create(
            _actor(request),
            data,
            client_uuid=idempotency.client_uuid_from(request),
            request=request,
        )
        return Response(_detail(pour.pk), status=201 if created else 200)


class PourDetailView(_View):
    @extend_schema(
        operation_id="concretePoursRetrieve", responses={200: s.PourDetailSerializer}
    )
    def get(self, request: Request, pk: int) -> Response:
        return Response(_detail(pk))


class DistributeView(_View):
    permission_classes = [_MANAGE]

    @_action("concreteDistribute", s.ConcreteDistributeSerializer)
    def post(self, request: Request, pk: int) -> Response:
        data = _validated(s.ConcreteDistributeSerializer, request.data)
        services.distribute(
            _actor(request),
            _pour(pk),
            technician=data["technician"],
            approved_appointment=data.get("approved_appointment"),
            planned_count=data["planned_count"],
            request=request,
        )
        return Response(_detail(pk))


class ExecuteView(_View):
    permission_classes = [_POUR]

    @_action("concreteExecute", s.ConcreteExecuteSerializer)
    def post(self, request: Request, pk: int) -> Response:
        data = _validated(s.ConcreteExecuteSerializer, request.data)
        services.execute(
            _actor(request),
            _pour(pk),
            data["loads"],
            data["photos"],
            client_uuid=idempotency.client_uuid_from(request),
            request=request,
        )
        return Response(_detail(pk))


class ReceiverView(_View):
    permission_classes = [_MANAGE]

    @_action("concreteAssignReceiver", s.ConcreteReceiverSerializer)
    def post(self, request: Request, pk: int) -> Response:
        data = _validated(s.ConcreteReceiverSerializer, request.data)
        services.assign_receiver(
            _actor(request), _pour(pk), data["receiver"], request=request
        )
        return Response(_detail(pk))


class DeliverView(_View):
    permission_classes = [_RECEIVE]

    @_action("concreteDeliver", s.ConcretePhotosSerializer)
    def post(self, request: Request, pk: int) -> Response:
        data = _validated(s.ConcretePhotosSerializer, request.data)
        services.deliver(
            _actor(request),
            _pour(pk),
            data["photos"],
            client_uuid=idempotency.client_uuid_from(request),
            request=request,
        )
        return Response(_detail(pk))


class CodeView(_View):
    permission_classes = [_CODE]

    @_action("concreteCode", s.ConcreteCodeSerializer)
    def post(self, request: Request, pk: int) -> Response:
        data = _validated(s.ConcreteCodeSerializer, request.data)
        services.code(
            _actor(request),
            _pour(pk),
            count=data.get("count"),
            path=data["path"],
            labels_match=data["labels_match"],
            intact=data["intact"],
            photos=data["photos"],
            client_uuid=idempotency.client_uuid_from(request),
            request=request,
        )
        return Response(_detail(pk))


class NonconformityView(_View):
    permission_classes = [_CODE]

    @_action("concreteNonconformity", s.ConcreteReasonSerializer)
    def post(self, request: Request, pk: int) -> Response:
        data = _validated(s.ConcreteReasonSerializer, request.data)
        services.nonconformity(
            _actor(request), _pour(pk), data["reason"], request=request
        )
        return Response(_detail(pk))


class FixView(_View):
    permission_classes = [_CODE]

    @_action("concreteFixNonconformity", s.ConcreteDecisionSerializer)
    def post(self, request: Request, pk: int) -> Response:
        data = _validated(s.ConcreteDecisionSerializer, request.data)
        services.fix_nonconformity(
            _actor(request), _pour(pk), data["decision"], request=request
        )
        return Response(_detail(pk))


class TankView(_View):
    permission_classes = [_STORE]

    @_action("concreteTank", s.ConcretePhotosSerializer)
    def post(self, request: Request, pk: int) -> Response:
        data = _validated(s.ConcretePhotosSerializer, request.data)
        services.store(
            _actor(request),
            _pour(pk),
            data["photos"],
            client_uuid=idempotency.client_uuid_from(request),
            request=request,
        )
        return Response(_detail(pk))


# Age groups ---------------------------------------------------------------------------


class EarlyView(_View):
    permission_classes = [_MANAGE]

    @_action("concreteOpenEarly", s.ConcreteReasonSerializer)
    def post(self, request: Request, pk: int, age: int) -> Response:
        data = _validated(s.ConcreteReasonSerializer, request.data)
        services.open_early(
            _actor(request), _pour(pk), age, data["reason"], request=request
        )
        return Response(_detail(pk))


class ExtractView(_View):
    permission_classes = [_STORE]

    @_action("concreteExtract", s.ConcretePhotosSerializer)
    def post(self, request: Request, pk: int, age: int) -> Response:
        data = _validated(s.ConcretePhotosSerializer, request.data)
        services.extract(
            _actor(request),
            _pour(pk),
            age,
            data["photos"],
            client_uuid=idempotency.client_uuid_from(request),
            request=request,
        )
        return Response(_detail(pk))


class ResultsView(_View):
    permission_classes = [_CRUSH]

    @extend_schema(
        operation_id="concreteResults",
        request=s.ConcreteResultsSerializer,
        responses={200: s.ConcreteResultsAnswerSerializer},
    )
    def post(self, request: Request, pk: int, age: int) -> Response:
        data = _validated(s.ConcreteResultsSerializer, request.data)
        missing = services.save_results(
            _actor(request),
            _pour(pk),
            age,
            data["rows"],
            client_uuid=idempotency.client_uuid_from(request),
            request=request,
        )
        return Response({"missing": missing, "pour": _detail(pk)})


class ReportView(_View):
    @extend_schema(
        operation_id="concreteReport", responses={200: s.ConcreteReportSerializer}
    )
    def get(self, request: Request, pk: int, age: int) -> Response:
        pour = get_object_or_404(
            services.pours().prefetch_related("loads", "photos", "reports"), pk=pk
        )
        return Response(
            s.ConcreteReportSerializer(services.report_data(pour, age)).data
        )


class SendView(_View):
    permission_classes = [_CRUSH]

    @_action("concreteSend")
    def post(self, request: Request, pk: int, age: int) -> Response:
        services.send(_actor(request), _pour(pk), age, request=request)
        return Response(_detail(pk))


class ReviewView(_View):
    permission_classes = [_MANAGE]

    @_action("concreteApproveReview")
    def post(self, request: Request, pk: int, age: int) -> Response:
        services.approve_review(_actor(request), _pour(pk), age, request=request)
        return Response(_detail(pk))


class ReturnView(_View):
    permission_classes = [_RETURN]

    @_action("concreteReturn", s.ConcreteReasonSerializer)
    def post(self, request: Request, pk: int, age: int) -> Response:
        data = _validated(s.ConcreteReasonSerializer, request.data)
        services.send_back(
            _actor(request), _pour(pk), age, data["reason"], request=request
        )
        return Response(_detail(pk))


class FinalView(_View):
    permission_classes = [_FINAL]

    @_action("concreteFinal")
    def post(self, request: Request, pk: int, age: int) -> Response:
        services.final_approve(_actor(request), _pour(pk), age, request=request)
        return Response(_detail(pk))


# Reading ------------------------------------------------------------------------------


class PhotoView(_View):
    @extend_schema(
        operation_id="concretePhoto", responses={(200, "image/*"): OpenApiTypes.BINARY}
    )
    def get(self, request: Request, pk: int, photo: int) -> HttpResponseBase:
        found = get_object_or_404(_pour(pk).photos.select_related("file"), pk=photo)
        return files.stream_file(found.file, inline=True)


class BoardView(_View):
    @extend_schema(
        operation_id="concreteTankBoard", responses={200: s.ConcreteBoardSerializer}
    )
    def get(self, request: Request) -> Response:
        return Response(s.ConcreteBoardSerializer(services.tank_board()).data)


class PeopleView(_View):
    permission_classes = [_MANAGE]

    @extend_schema(
        operation_id="concretePeople",
        parameters=[s.ConcreteRoleSerializer],
        responses={200: s.ConcretePersonSerializer(many=True)},
    )
    def get(self, request: Request) -> Response:
        role = _validated(s.ConcreteRoleSerializer, request.query_params)["role"]
        rows = [
            {"id": user.pk, "name": services.who(user)}
            for user in services.people(ROLES[role])
        ]
        return Response(s.ConcretePersonSerializer(rows, many=True).data)
