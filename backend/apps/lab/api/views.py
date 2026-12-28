"""The lab's common API (under /api/v1/lab/; Phase 5).

Every endpoint needs `lab.access`, except the trial endpoints (an admin code).
"""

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

from apps.access.checks import requires
from apps.accounts.models import User
from apps.core import files, idempotency, trial

from .. import labsettings, services
from ..models import Alert, InboxItem, LabTemplate, Task
from .serializers import (
    AlertSerializer,
    InboxCreateSerializer,
    InboxCustomerSerializer,
    InboxFilterSerializer,
    InboxItemSerializer,
    InboxUpdateSerializer,
    PersonSerializer,
    SettingSpecSerializer,
    SettingsWriteSerializer,
    TaskAssignSerializer,
    TaskFilterSerializer,
    TaskSerializer,
    TemplateCreateSerializer,
    TemplateSerializer,
    TodaySerializer,
    TrialCountsSerializer,
    TrialDeletedSerializer,
    TrialDeleteSerializer,
    setting_rows,
)

_ACCESS = requires("lab.access")
_ASSIGN = requires("lab.access", "lab.tasks.assign")
_MANAGER = requires("lab.access", "lab.alerts.view_all")
_INBOX = requires("lab.access", "lab.inbox.manage")
_INBOX_CUSTOMER = requires("lab.access", "lab.inbox.manage", "master.customer.create")
_SETTINGS = requires("lab.access", "lab.settings.manage")
_TRIAL = requires("admin.trial.delete")


def _actor(request: Request) -> User:
    return cast("User", request.user)


def _validated(serializer_class: type[Serializer[Any]], data: Any) -> dict[str, Any]:
    serializer = serializer_class(data=data)
    serializer.is_valid(raise_exception=True)
    return dict(serializer.validated_data)


@method_decorator(never_cache, name="dispatch")
class _LabView(APIView):
    permission_classes = [_ACCESS]


# «لوحة اليوم» -----------------------------------------------------------------


class TodayView(_LabView):
    @extend_schema(operation_id="labToday", responses={200: TodaySerializer})
    def get(self, request: Request) -> Response:
        user = _actor(request)
        manager = services.is_manager(user)
        body = {
            "alerts": services.visible_alerts(user).order_by("since")[:50],
            "my_tasks": services.my_tasks(user).select_related("assignee", "from_user")[
                :50
            ],
            "team_tasks": services.team_tasks(user).select_related(
                "assignee", "from_user"
            )[:50]
            if manager
            else None,
            "cards": services.today_cards(user),
        }
        return Response(TodaySerializer(body).data)


# Tasks ------------------------------------------------------------------------


@extend_schema_view(
    get=extend_schema(operation_id="labTasksList", parameters=[TaskFilterSerializer]),
    post=extend_schema(
        operation_id="labTasksAssign",
        request=TaskAssignSerializer,
        responses={201: TaskSerializer},
    ),
)
class TaskListView(_LabView, ListAPIView[Task]):
    serializer_class = TaskSerializer

    def get_permissions(self) -> list[Any]:
        if self.request.method == "POST":
            return [_ASSIGN()]
        return [*super().get_permissions()]

    def get_queryset(self) -> QuerySet[Task]:
        user = _actor(self.request)
        scope = _validated(TaskFilterSerializer, self.request.query_params)["scope"]
        if scope == "team":
            tasks = services.team_tasks(user)
        elif scope == "done":
            tasks = (
                services.visible_tasks(user)
                .filter(done_at__isnull=False)
                .order_by("-done_at", "-pk")
            )
        else:
            tasks = services.my_tasks(user)
        return tasks.select_related("assignee", "from_user", "link_type")

    def post(self, request: Request) -> Response:
        data = _validated(TaskAssignSerializer, request.data)
        task = services.assign_task(_actor(request), request=request, **data)
        return Response(TaskSerializer(task).data, status=status.HTTP_201_CREATED)


class TaskDoneView(_LabView):
    @extend_schema(
        operation_id="labTasksDone", request=None, responses={200: TaskSerializer}
    )
    def post(self, request: Request, pk: int) -> Response:
        user = _actor(request)
        task = get_object_or_404(services.visible_tasks(user), pk=pk)
        task = services.finish_task(user, task, request=request)
        return Response(TaskSerializer(task).data)


class AssigneesView(_LabView):
    permission_classes = [_ASSIGN]

    @extend_schema(
        operation_id="labAssignees", responses={200: PersonSerializer(many=True)}
    )
    def get(self, request: Request) -> Response:
        return Response(PersonSerializer(services.lab_members(), many=True).data)


# Alerts -----------------------------------------------------------------------


class AlertListView(_LabView, ListAPIView[Alert]):
    serializer_class = AlertSerializer
    pagination_class = None

    @extend_schema(operation_id="labAlertsList")
    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        return super().get(request, *args, **kwargs)

    def get_queryset(self) -> QuerySet[Alert]:
        return services.visible_alerts(_actor(self.request)).order_by("since")[:200]


class AlertResolveView(_LabView):
    permission_classes = [_MANAGER]

    @extend_schema(operation_id="labAlertsResolve", request=None, responses={204: None})
    def post(self, request: Request, pk: int) -> Response:
        alert = get_object_or_404(Alert, pk=pk)
        services.resolve_alert(_actor(request), alert, request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)


# Intake inbox -----------------------------------------------------------------


def _inbox_body(pk: int) -> dict[str, Any]:
    item = InboxItem.objects.select_related("customer", "created_by", "handled_by").get(
        pk=pk
    )
    return dict(InboxItemSerializer(item).data)


@extend_schema_view(
    get=extend_schema(operation_id="labInboxList", parameters=[InboxFilterSerializer]),
    post=extend_schema(
        operation_id="labInboxCreate",
        request=InboxCreateSerializer,
        responses={201: InboxItemSerializer, 200: InboxItemSerializer},
    ),
)
class InboxListView(_LabView, ListAPIView[InboxItem]):
    """50 per page, newest first."""

    permission_classes = [_INBOX]
    serializer_class = InboxItemSerializer

    def get_queryset(self) -> QuerySet[InboxItem]:
        wanted = _validated(InboxFilterSerializer, self.request.query_params)
        return InboxItem.objects.filter(status=wanted["status"]).select_related(
            "customer", "created_by", "handled_by"
        )

    def post(self, request: Request) -> Response:
        data = _validated(InboxCreateSerializer, request.data)
        client_uuid = idempotency.client_uuid_from(request)
        item, created = services.create_inbox_item(
            _actor(request), data, client_uuid=client_uuid, request=request
        )
        code = status.HTTP_201_CREATED if created else status.HTTP_200_OK
        return Response(_inbox_body(item.pk), status=code)


class _InboxItemView(_LabView):
    permission_classes = [_INBOX]

    def _item(self, pk: int) -> InboxItem:
        return get_object_or_404(InboxItem, pk=pk)


@extend_schema_view(
    get=extend_schema(operation_id="labInboxRetrieve"),
    patch=extend_schema(operation_id="labInboxPartialUpdate"),
)
class InboxDetailView(_InboxItemView):
    @extend_schema(responses={200: InboxItemSerializer})
    def get(self, request: Request, pk: int) -> Response:
        return Response(_inbox_body(self._item(pk).pk))

    @extend_schema(request=InboxUpdateSerializer, responses={200: InboxItemSerializer})
    def patch(self, request: Request, pk: int) -> Response:
        serializer = InboxUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        item = services.update_inbox_item(
            _actor(request), self._item(pk), serializer.validated_data, request=request
        )
        return Response(_inbox_body(item.pk))


class InboxExtractView(_InboxItemView):
    @extend_schema(
        operation_id="labInboxExtract",
        request=None,
        responses={200: InboxItemSerializer},
    )
    def post(self, request: Request, pk: int) -> Response:
        item = services.extract_with_ai(
            _actor(request), self._item(pk), request=request
        )
        return Response(_inbox_body(item.pk))


class InboxCustomerView(_InboxItemView):
    permission_classes = [_INBOX_CUSTOMER]

    @extend_schema(
        operation_id="labInboxCreateCustomer",
        request=InboxCustomerSerializer,
        responses={201: InboxItemSerializer},
    )
    def post(self, request: Request, pk: int) -> Response:
        data = _validated(InboxCustomerSerializer, request.data)
        item = self._item(pk)
        services.create_customer_from(_actor(request), item, data, request=request)
        return Response(_inbox_body(item.pk), status=status.HTTP_201_CREATED)


def _inbox_action(name: str, action: Any) -> type[_InboxItemView]:
    class View(_InboxItemView):
        @extend_schema(
            operation_id=name, request=None, responses={200: InboxItemSerializer}
        )
        def post(self, request: Request, pk: int) -> Response:
            item = self._item(pk)
            action(_actor(request), item, request=request)
            return Response(_inbox_body(item.pk))

    View.__name__ = f"{name}View"
    return View


InboxHandledView = _inbox_action("labInboxHandled", services.mark_handled)
InboxDismissView = _inbox_action("labInboxDismiss", services.dismiss)
InboxReopenView = _inbox_action("labInboxReopen", services.reopen)


# Settings and templates -------------------------------------------------------


class SettingsView(_LabView):
    """Anyone in the lab may read them (P7/P8 screens use them); changing needs
    `lab.settings.manage`."""

    def get_permissions(self) -> list[Any]:
        if self.request.method == "PATCH":
            return [_SETTINGS()]
        return [*super().get_permissions()]

    @extend_schema(
        operation_id="labSettingsRetrieve",
        responses={200: SettingSpecSerializer(many=True)},
    )
    def get(self, request: Request) -> Response:
        rows = setting_rows(labsettings.all_values())
        return Response(SettingSpecSerializer(rows, many=True).data)

    @extend_schema(
        operation_id="labSettingsUpdate",
        request=SettingsWriteSerializer,
        responses={200: SettingSpecSerializer(many=True)},
    )
    def patch(self, request: Request) -> Response:
        data = _validated(SettingsWriteSerializer, request.data)
        values = services.update_settings(
            _actor(request), data["values"], request=request
        )
        return Response(SettingSpecSerializer(setting_rows(values), many=True).data)


@extend_schema_view(
    get=extend_schema(operation_id="labTemplatesList"),
    post=extend_schema(
        operation_id="labTemplatesCreate",
        request=TemplateCreateSerializer,
        responses={201: TemplateSerializer},
    ),
)
class TemplateListView(_LabView, ListAPIView[LabTemplate]):
    permission_classes = [_SETTINGS]
    serializer_class = TemplateSerializer
    pagination_class = None
    queryset = LabTemplate.objects.select_related("file", "created_by")

    def post(self, request: Request) -> Response:
        data = _validated(TemplateCreateSerializer, request.data)
        template = services.add_template(
            _actor(request),
            name=data["name"],
            notes=data.get("notes", ""),
            file=data["file"],
            request=request,
        )
        return Response(
            TemplateSerializer(template).data, status=status.HTTP_201_CREATED
        )


class TemplateDetailView(_LabView):
    permission_classes = [_SETTINGS]

    @extend_schema(operation_id="labTemplatesDestroy", responses={204: None})
    def delete(self, request: Request, pk: int) -> Response:
        template = get_object_or_404(LabTemplate, pk=pk)
        services.delete_template(_actor(request), template, request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class TemplateDownloadView(_LabView):
    permission_classes = [_SETTINGS]

    @extend_schema(
        operation_id="labTemplatesDownload",
        responses={
            (200, "application/octet-stream"): OpenApiResponse(
                response=OpenApiTypes.BINARY
            )
        },
    )
    def get(self, request: Request, pk: int) -> FileResponse:
        template = get_object_or_404(LabTemplate.objects.select_related("file"), pk=pk)
        return files.stream_file(template.file)


# Trial records (D-126) --------------------------------------------------------


@method_decorator(never_cache, name="dispatch")
class TrialView(APIView):
    permission_classes = [_TRIAL]

    @extend_schema(operation_id="trialCounts", responses={200: TrialCountsSerializer})
    def get(self, request: Request) -> Response:
        return Response({"counts": trial.counts()})

    @extend_schema(
        operation_id="trialDelete",
        request=TrialDeleteSerializer,
        responses={200: TrialDeletedSerializer},
    )
    def post(self, request: Request) -> Response:
        data = _validated(TrialDeleteSerializer, request.data)
        deleted = trial.delete_trial_records(
            _actor(request), data["confirm"], request=request
        )
        return Response({"deleted": deleted})
