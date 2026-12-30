"""The lab samples API (under /api/v1/samples/; Phase 9, D-147).

Reading, creating, receiving, uploading results and asking for an extra test
need `lab.samples.manage` or `lab.samples.approve`. Assigning tests, deciding
extra tests and issuing need `lab.samples.approve`. Payment is shown only to
holders of `lab.money.view`.
"""

from collections.abc import Callable
from typing import Any, TypeVar, cast

from django.db.models import Count, Q, QuerySet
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

from .. import rules, services
from ..models import Sample, State
from ..services import APPROVE, READERS
from . import serializers as s

MONEY = "lab.money.view"
_READ = requires_any(*READERS)
_APPROVE = requires(APPROVE)
_FILE = {(200, "application/octet-stream"): OpenApiTypes.BINARY}


def _actor(request: Request) -> User:
    return cast("User", request.user)


def _validated(serializer_class: type[Serializer[Any]], data: Any) -> dict[str, Any]:
    serializer = serializer_class(data=data)
    serializer.is_valid(raise_exception=True)
    return dict(serializer.validated_data)


def _context(request: Request) -> dict[str, Any]:
    codes = codes_for(_actor(request))
    return {"money": MONEY in codes, "approve": APPROVE in codes}


def _samples() -> QuerySet[Sample]:
    return (
        Sample.objects.select_related("customer")
        .annotate(
            tests_total=Count("tests", distinct=True),
            tests_done=Count("tests", filter=Q(tests__done=True), distinct=True),
        )
        .order_by("-created_at", "-pk")
    )


def _get(pk: int) -> Sample:
    return get_object_or_404(Sample, pk=pk)


def _detail(request: Request, sample: Sample, code: int = 200) -> Response:
    fresh = get_object_or_404(
        _samples()
        .select_related("received_by", "issued_by", "created_by")
        .prefetch_related(
            "tests__assignee",
            "tests__result_file",
            "extra_requests__requested_by",
            "photos",
        ),
        pk=sample.pk,
    )
    body = s.SampleDetailSerializer(fresh, context=_context(request)).data
    return Response(body, status=code)


@method_decorator(never_cache, name="dispatch")
class _View(APIView):
    permission_classes = [_READ]


_F = TypeVar("_F", bound=Callable[..., Any])


def _action(operation_id: str, request_serializer: Any = None) -> Callable[[_F], _F]:
    return extend_schema(
        operation_id=operation_id,
        request=request_serializer,
        responses={200: s.SampleDetailSerializer},
    )


@extend_schema_view(
    get=extend_schema(
        operation_id="samplesList", parameters=[s.SampleFilterSerializer]
    ),
    post=extend_schema(
        operation_id="samplesCreate",
        request=s.SampleCreateSerializer,
        responses={201: s.SampleDetailSerializer, 200: s.SampleDetailSerializer},
    ),
)
class SampleListView(_View, ListAPIView[Sample]):
    serializer_class = s.SampleSerializer

    def get_serializer_context(self) -> dict[str, Any]:
        return {**super().get_serializer_context(), **_context(self.request)}

    def get_queryset(self) -> QuerySet[Sample]:
        wanted = _validated(s.SampleFilterSerializer, self.request.query_params)
        rows = _samples()
        tab = wanted.get("tab", s.TabChoices.ALL)
        if tab == s.TabChoices.INBOX:
            rows = rows.filter(state=State.NEW)
        elif tab == s.TabChoices.MINE:
            mine = services.my_tests(_actor(self.request)).values("pk")
            rows = rows.filter(pk__in=mine)
        if "state" in wanted:
            rows = rows.filter(state=wanted["state"])
        if wanted.get("is_trial") is not None:
            rows = rows.filter(is_trial=wanted["is_trial"])
        return services.search(rows, wanted.get("q", ""))

    def post(self, request: Request) -> Response:
        data = _validated(s.SampleCreateSerializer, request.data)
        if MONEY not in codes_for(_actor(request)):
            data.pop("pay_status", None)
        sample, created = services.register(
            _actor(request),
            data,
            client_uuid=idempotency.client_uuid_from(request),
            request=request,
        )
        return _detail(request, sample, 201 if created else 200)


class SampleDetailView(_View):
    @extend_schema(
        operation_id="samplesRetrieve", responses={200: s.SampleDetailSerializer}
    )
    def get(self, request: Request, pk: int) -> Response:
        return _detail(request, _get(pk))


class ReceiveView(_View):
    @_action("samplesReceive", s.SampleReceiveSerializer)
    def post(self, request: Request, pk: int) -> Response:
        sample = _get(pk)
        data = _validated(s.SampleReceiveSerializer, request.data)
        services.receive(
            _actor(request),
            sample,
            mode=data["mode"],
            photos=list(data["photos"]),
            request=request,
        )
        return _detail(request, sample)


class AssignView(_View):
    permission_classes = [_APPROVE]

    @_action("samplesAssign", s.SampleAssignSerializer)
    def post(self, request: Request, pk: int, tid: int) -> Response:
        sample = _get(pk)
        data = _validated(s.SampleAssignSerializer, request.data)
        assignee = User.objects.filter(pk=data["assignee"]).first()
        if assignee is None:
            raise Http404
        services.assign(_actor(request), sample, tid, assignee, request=request)
        return _detail(request, sample)


class ResultView(_View):
    @_action("samplesResult", s.SampleResultSerializer)
    def post(self, request: Request, pk: int, tid: int) -> Response:
        sample = _get(pk)
        data = _validated(s.SampleResultSerializer, request.data)
        services.upload_result(
            _actor(request), sample, tid, data["file"], request=request
        )
        return _detail(request, sample)

    @extend_schema(operation_id="samplesResultFile", responses=_FILE)
    def get(self, request: Request, pk: int, tid: int) -> HttpResponseBase:
        test = get_object_or_404(_get(pk).tests.select_related("result_file"), pk=tid)
        if test.result_file is None:
            raise Http404
        return files.stream_file(test.result_file, inline=True)


class PhotoImageView(_View):
    @extend_schema(operation_id="samplesPhotoImage", responses=_FILE)
    def get(self, request: Request, pk: int, photo: int) -> HttpResponseBase:
        found = get_object_or_404(_get(pk).photos.select_related("file"), pk=photo)
        return files.stream_file(found.file, inline=True)


class ExtraView(_View):
    @_action("samplesExtraRequest", s.SampleExtraWriteSerializer)
    def post(self, request: Request, pk: int) -> Response:
        sample = _get(pk)
        data = _validated(s.SampleExtraWriteSerializer, request.data)
        services.request_extra(
            _actor(request), sample, data["key"], data["reason"], request=request
        )
        return _detail(request, sample)


class DecideView(_View):
    permission_classes = [_APPROVE]

    @_action("samplesExtraDecide", s.SampleDecideSerializer)
    def post(self, request: Request, pk: int, eid: int) -> Response:
        sample = _get(pk)
        data = _validated(s.SampleDecideSerializer, request.data)
        services.decide_extra(
            _actor(request), sample, eid, data["approve"], request=request
        )
        return _detail(request, sample)


class IssueView(_View):
    permission_classes = [_APPROVE]

    @_action("samplesIssue")
    def post(self, request: Request, pk: int) -> Response:
        sample = _get(pk)
        services.issue(_actor(request), sample, request=request)
        return _detail(request, sample)


class CatalogueView(_View):
    @extend_schema(
        operation_id="samplesCatalogue", responses={200: s.SampleCatalogueSerializer}
    )
    def get(self, request: Request) -> Response:
        body = {
            "tests": [
                {"key": k, "name": d.name, "standard": d.standard}
                for k, d in rules.TESTDEF.items()
            ],
            "types": [
                {
                    "key": k,
                    "title": t.label,
                    "prefix": t.prefix,
                    "default": list(t.default),
                    "optional": list(t.optional),
                }
                for k, t in rules.SAMPTYPE.items()
            ],
        }
        return Response(s.SampleCatalogueSerializer(body).data)


class TesterListView(_View):
    @extend_schema(
        operation_id="samplesTesters",
        responses={200: s.SampleTesterSerializer(many=True)},
    )
    def get(self, request: Request) -> Response:
        rows = [
            {"id": u.pk, "name": u.display_name or u.username}
            for u in services.testers()
        ]
        return Response(s.SampleTesterSerializer(rows, many=True).data)
