"""The master data (under /api/v1/master/).

Anyone in either section reads (D-091); writing needs the code D-097 names. Every
change goes through `apps.master.services`.
"""

from typing import Any, Generic, TypeVar, cast

from django.db.models import Model, Prefetch, QuerySet
from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import status
from rest_framework.generics import ListAPIView
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.serializers import BaseSerializer, Serializer
from rest_framework.views import APIView

from apps.access.checks import requires, requires_any, requires_to_write
from apps.accounts.models import User
from apps.master import search, services
from apps.master.models import (
    Customer,
    EngineeringOffice,
    Plot,
    PlotOwner,
    Project,
    Record,
)

from .serializers import (
    CustomerFilterSerializer,
    CustomerSerializer,
    CustomerWriteSerializer,
    DuplicateCustomerSerializer,
    DuplicateQuerySerializer,
    FindByIdSerializer,
    IdNumberSerializer,
    ListFilterSerializer,
    OfficeSerializer,
    OfficeWriteSerializer,
    PlotFilterSerializer,
    PlotOwnerWriteSerializer,
    PlotSerializer,
    PlotWriteSerializer,
    ProjectFilterSerializer,
    ProjectSerializer,
    ProjectWriteSerializer,
)

_READ = requires_any("barcode.access", "lab.access")
_CREATE_CUSTOMER = requires_to_write("master.customer.create")
_EDIT_CUSTOMER = requires_to_write("master.customer.edit")
_MANAGE_OFFICES = requires_to_write("master.office.manage")
_EDIT_PLOTS = requires_to_write("master.plot.edit")
_APPROVE_PLOTS = requires("master.plot.approve")
_VIEW_IDS = requires("master.customer.view_ids")
_DELETE_PROJECTS = requires_to_write("master.project.delete")


def _actor(request: Request) -> User:
    return cast("User", request.user)


def _customers() -> QuerySet[Customer]:
    return Customer.objects.select_related("usual_office")


def _offices() -> QuerySet[EngineeringOffice]:
    return EngineeringOffice.objects.all()


def _plots() -> QuerySet[Plot]:
    owners = PlotOwner.objects.select_related("customer")
    return (
        Plot.objects.select_related("approved_by")
        .prefetch_related(
            Prefetch("owners", queryset=owners.order_by("-is_current", "-pk"))
        )
        .order_by("city", "key", "pk")
    )


def _projects() -> QuerySet[Project]:
    return Project.objects.select_related("customer", "office", "plot")


def _validated(
    serializer_class: type[Serializer[Any]], data: Any, *, partial: bool = False
) -> dict[str, Any]:
    serializer = serializer_class(data=data, partial=partial)
    serializer.is_valid(raise_exception=True)
    return dict(serializer.validated_data)


R = TypeVar("R", bound=Record)
M = TypeVar("M", bound=Model)


@method_decorator(never_cache, name="dispatch")
class _MasterView(APIView):
    """Personal data: never cached."""


# Shared by the four kinds of record --------------------------------------------


class _ListView(_MasterView, ListAPIView[R], Generic[R]):
    """A paged list, filtered by `filter_class`; `POST` adds a record."""

    filter_class: type[ListFilterSerializer] = ListFilterSerializer
    serializer_class: type[BaseSerializer[R]]

    def records(self) -> QuerySet[R]:
        raise NotImplementedError

    def narrow(self, found: QuerySet[R], wanted: dict[str, Any]) -> QuerySet[R]:
        raise NotImplementedError

    def get_queryset(self) -> QuerySet[R]:
        wanted = _validated(self.filter_class, self.request.query_params)
        archived = wanted.get("archived") == "true"
        return self.narrow(self.records().filter(is_archived=archived), wanted)

    def created(self, record: R) -> Response:
        serializer = self.get_serializer(self.records().get(pk=record.pk))
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class _RecordView(_MasterView, Generic[R]):
    """One record: read, partly change, delete."""

    output: type[BaseSerializer[R]]
    write_class: type[Serializer[Any]]

    def records(self) -> QuerySet[R]:
        raise NotImplementedError

    def change(self, request: Request, record: R, data: dict[str, Any]) -> None:
        raise NotImplementedError

    def record(self, pk: int) -> R:
        return get_object_or_404(self.records(), pk=pk)

    def respond(self, pk: int) -> Response:
        # Read again: the services change their own copy of the row.
        return Response(self.output(self.record(pk)).data)

    def get(self, request: Request, pk: int) -> Response:
        return self.respond(pk)

    def patch(self, request: Request, pk: int) -> Response:
        record = self.record(pk)
        data = _validated(self.write_class, request.data, partial=True)
        self.change(request, record, data)
        return self.respond(pk)

    def delete(self, request: Request, pk: int) -> Response:
        services.delete(_actor(request), self.record(pk), request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class _ArchiveView(_MasterView, Generic[M]):
    """`POST` archives, or restores when `archive` is False (D-089)."""

    archive = True
    output: type[BaseSerializer[M]]

    def records(self) -> QuerySet[M]:
        raise NotImplementedError

    def post(self, request: Request, pk: int) -> Response:
        record = cast("Record", get_object_or_404(self.records(), pk=pk))
        change = services.archive if self.archive else services.restore
        change(_actor(request), record, request=request)
        return Response(self.output(get_object_or_404(self.records(), pk=pk)).data)


# Customers ----------------------------------------------------------------------


@extend_schema_view(
    get=extend_schema(
        operation_id="masterCustomersList", parameters=[CustomerFilterSerializer]
    )
)
class CustomerListView(_ListView[Customer]):
    permission_classes = [_READ, _CREATE_CUSTOMER]
    serializer_class = CustomerSerializer
    filter_class = CustomerFilterSerializer

    def records(self) -> QuerySet[Customer]:
        return _customers()

    def narrow(
        self, found: QuerySet[Customer], wanted: dict[str, Any]
    ) -> QuerySet[Customer]:
        if kind := wanted.get("kind"):
            found = found.filter(kind=kind)
        if q := wanted.get("q"):
            found = search.customers(found, q)
        return found

    @extend_schema(
        operation_id="masterCustomersCreate",
        request=CustomerWriteSerializer,
        responses={201: CustomerSerializer},
    )
    def post(self, request: Request) -> Response:
        data = _validated(CustomerWriteSerializer, request.data)
        customer = services.create_customer(_actor(request), data, request=request)
        return self.created(customer)


class CustomerDuplicatesView(_MasterView):
    permission_classes = [_READ]

    @extend_schema(
        operation_id="masterCustomersDuplicates",
        parameters=[DuplicateQuerySerializer],
        responses={200: DuplicateCustomerSerializer(many=True)},
    )
    def get(self, request: Request) -> Response:
        wanted = _validated(DuplicateQuerySerializer, request.query_params)
        exclude = wanted.get("exclude")
        found = services.customer_duplicates(
            wanted.get("name", ""),
            [wanted.get("mobile", ""), wanted.get("mobile2", "")],
            exclude=Customer.objects.filter(pk=exclude).first() if exclude else None,
        )
        return Response(DuplicateCustomerSerializer(found, many=True).data)


@extend_schema_view(
    get=extend_schema(
        operation_id="masterCustomersRetrieve", responses={200: CustomerSerializer}
    ),
    patch=extend_schema(
        operation_id="masterCustomersUpdate",
        request=CustomerWriteSerializer(partial=True),
        responses={200: CustomerSerializer},
    ),
    delete=extend_schema(operation_id="masterCustomersDestroy", responses={204: None}),
)
class CustomerDetailView(_RecordView[Customer]):
    permission_classes = [_READ, _EDIT_CUSTOMER]
    output = CustomerSerializer
    write_class = CustomerWriteSerializer

    def records(self) -> QuerySet[Customer]:
        return _customers()

    def change(self, request: Request, record: Customer, data: dict[str, Any]) -> None:
        services.update_customer(_actor(request), record, data, request=request)


@extend_schema_view(
    post=extend_schema(
        operation_id="masterCustomersArchive",
        request=None,
        responses={200: CustomerSerializer},
    )
)
class CustomerArchiveView(_ArchiveView[Customer]):
    permission_classes = [_READ, _EDIT_CUSTOMER]
    output = CustomerSerializer

    def records(self) -> QuerySet[Customer]:
        return _customers()


@extend_schema_view(
    post=extend_schema(
        operation_id="masterCustomersRestore",
        request=None,
        responses={200: CustomerSerializer},
    )
)
class CustomerRestoreView(CustomerArchiveView):
    archive = False


class CustomerIdNumberView(_MasterView):
    permission_classes = [_READ, _VIEW_IDS]

    @extend_schema(
        operation_id="masterCustomersIdNumber", responses={200: IdNumberSerializer}
    )
    def get(self, request: Request, pk: int) -> Response:
        customer = get_object_or_404(Customer, pk=pk)
        number = services.reveal_id_number(_actor(request), customer, request=request)
        return Response({"id_number": number})


class CustomerFindByIdView(_MasterView):
    """A POST, so that the number is never part of an address (D-103)."""

    permission_classes = [_READ, _VIEW_IDS]

    @extend_schema(
        operation_id="masterCustomersFindById",
        request=FindByIdSerializer,
        responses={200: CustomerSerializer(many=True)},
    )
    def post(self, request: Request) -> Response:
        wanted = _validated(FindByIdSerializer, request.data)
        found = services.find_customers_by_id(
            _actor(request), wanted["id_number"], request=request
        )
        return Response(CustomerSerializer(found, many=True).data)


# Offices ------------------------------------------------------------------------


@extend_schema_view(
    get=extend_schema(
        operation_id="masterOfficesList", parameters=[ListFilterSerializer]
    )
)
class OfficeListView(_ListView[EngineeringOffice]):
    permission_classes = [_READ, _MANAGE_OFFICES]
    serializer_class = OfficeSerializer

    def records(self) -> QuerySet[EngineeringOffice]:
        return _offices()

    def narrow(
        self, found: QuerySet[EngineeringOffice], wanted: dict[str, Any]
    ) -> QuerySet[EngineeringOffice]:
        q = wanted.get("q")
        return search.offices(found, q) if q else found

    @extend_schema(
        operation_id="masterOfficesCreate",
        request=OfficeWriteSerializer,
        responses={201: OfficeSerializer},
    )
    def post(self, request: Request) -> Response:
        data = _validated(OfficeWriteSerializer, request.data)
        office = services.create_office(_actor(request), data, request=request)
        return self.created(office)


@extend_schema_view(
    get=extend_schema(
        operation_id="masterOfficesRetrieve", responses={200: OfficeSerializer}
    ),
    patch=extend_schema(
        operation_id="masterOfficesUpdate",
        request=OfficeWriteSerializer(partial=True),
        responses={200: OfficeSerializer},
    ),
    delete=extend_schema(operation_id="masterOfficesDestroy", responses={204: None}),
)
class OfficeDetailView(_RecordView[EngineeringOffice]):
    permission_classes = [_READ, _MANAGE_OFFICES]
    output = OfficeSerializer
    write_class = OfficeWriteSerializer

    def records(self) -> QuerySet[EngineeringOffice]:
        return _offices()

    def change(
        self, request: Request, record: EngineeringOffice, data: dict[str, Any]
    ) -> None:
        services.update_office(_actor(request), record, data, request=request)


@extend_schema_view(
    post=extend_schema(
        operation_id="masterOfficesArchive",
        request=None,
        responses={200: OfficeSerializer},
    )
)
class OfficeArchiveView(_ArchiveView[EngineeringOffice]):
    permission_classes = [_READ, _MANAGE_OFFICES]
    output = OfficeSerializer

    def records(self) -> QuerySet[EngineeringOffice]:
        return _offices()


@extend_schema_view(
    post=extend_schema(
        operation_id="masterOfficesRestore",
        request=None,
        responses={200: OfficeSerializer},
    )
)
class OfficeRestoreView(OfficeArchiveView):
    archive = False


# Plots --------------------------------------------------------------------------


@extend_schema_view(
    get=extend_schema(operation_id="masterPlotsList", parameters=[PlotFilterSerializer])
)
class PlotListView(_ListView[Plot]):
    permission_classes = [_READ, _EDIT_PLOTS]
    serializer_class = PlotSerializer
    filter_class = PlotFilterSerializer

    def records(self) -> QuerySet[Plot]:
        return _plots()

    def narrow(self, found: QuerySet[Plot], wanted: dict[str, Any]) -> QuerySet[Plot]:
        if approved := wanted.get("approved"):
            found = found.filter(approved_at__isnull=approved == "false")
        if q := wanted.get("q"):
            found = search.plots(found, q)
        return found

    @extend_schema(
        operation_id="masterPlotsCreate",
        request=PlotWriteSerializer,
        responses={201: PlotSerializer},
    )
    def post(self, request: Request) -> Response:
        data = _validated(PlotWriteSerializer, request.data)
        plot = services.create_plot(_actor(request), data, request=request)
        return self.created(plot)


@extend_schema_view(
    get=extend_schema(
        operation_id="masterPlotsRetrieve", responses={200: PlotSerializer}
    ),
    patch=extend_schema(
        operation_id="masterPlotsUpdate",
        request=PlotWriteSerializer(partial=True),
        responses={200: PlotSerializer},
    ),
    delete=extend_schema(operation_id="masterPlotsDestroy", responses={204: None}),
)
class PlotDetailView(_RecordView[Plot]):
    permission_classes = [_READ, _EDIT_PLOTS]
    output = PlotSerializer
    write_class = PlotWriteSerializer

    def records(self) -> QuerySet[Plot]:
        return _plots()

    def change(self, request: Request, record: Plot, data: dict[str, Any]) -> None:
        services.update_plot(_actor(request), record, data, request=request)


@extend_schema_view(
    post=extend_schema(
        operation_id="masterPlotsArchive",
        request=None,
        responses={200: PlotSerializer},
    )
)
class PlotArchiveView(_ArchiveView[Plot]):
    permission_classes = [_READ, _EDIT_PLOTS]
    output = PlotSerializer

    def records(self) -> QuerySet[Plot]:
        return _plots()


@extend_schema_view(
    post=extend_schema(
        operation_id="masterPlotsRestore",
        request=None,
        responses={200: PlotSerializer},
    )
)
class PlotRestoreView(PlotArchiveView):
    archive = False


class PlotApproveView(_MasterView):
    permission_classes = [_READ, _APPROVE_PLOTS]

    @extend_schema(
        operation_id="masterPlotsApprove",
        request=None,
        responses={200: PlotSerializer},
    )
    def post(self, request: Request, pk: int) -> Response:
        plot = get_object_or_404(Plot, pk=pk)
        services.approve_plot(_actor(request), plot, request=request)
        return Response(PlotSerializer(_plots().get(pk=pk)).data)


class PlotOwnersView(_MasterView):
    permission_classes = [_READ, _EDIT_PLOTS]

    @extend_schema(
        operation_id="masterPlotsOwnersCreate",
        request=PlotOwnerWriteSerializer,
        responses={200: PlotSerializer},
    )
    def post(self, request: Request, pk: int) -> Response:
        plot = get_object_or_404(Plot, pk=pk)
        data = _validated(PlotOwnerWriteSerializer, request.data)
        services.set_owner(
            _actor(request),
            plot,
            data["name"],
            data.get("customer"),
            data.get("since"),
            request=request,
        )
        return Response(PlotSerializer(_plots().get(pk=pk)).data)


# Projects -----------------------------------------------------------------------


@extend_schema_view(
    get=extend_schema(
        operation_id="masterProjectsList", parameters=[ProjectFilterSerializer]
    )
)
class ProjectListView(_ListView[Project]):
    permission_classes = [_READ]
    serializer_class = ProjectSerializer
    filter_class = ProjectFilterSerializer

    def records(self) -> QuerySet[Project]:
        return _projects()

    def narrow(
        self, found: QuerySet[Project], wanted: dict[str, Any]
    ) -> QuerySet[Project]:
        for name in ("customer", "office", "plot"):
            if name in wanted:
                found = found.filter(**{f"{name}_id": wanted[name]})
        if q := wanted.get("q"):
            found = search.projects(found, q)
        return found

    @extend_schema(
        operation_id="masterProjectsCreate",
        request=ProjectWriteSerializer,
        responses={201: ProjectSerializer},
    )
    def post(self, request: Request) -> Response:
        data = _validated(ProjectWriteSerializer, request.data)
        project = services.create_project(_actor(request), data, request=request)
        return self.created(project)


@extend_schema_view(
    get=extend_schema(
        operation_id="masterProjectsRetrieve", responses={200: ProjectSerializer}
    ),
    patch=extend_schema(
        operation_id="masterProjectsUpdate",
        request=ProjectWriteSerializer(partial=True),
        responses={200: ProjectSerializer},
    ),
    delete=extend_schema(operation_id="masterProjectsDestroy", responses={204: None}),
)
class ProjectDetailView(_RecordView[Project]):
    # Anyone in a section edits a project; only deleting needs more (D-097).
    permission_classes = [_READ]
    output = ProjectSerializer
    write_class = ProjectWriteSerializer

    def get_permissions(self) -> list[Any]:
        extra = [_DELETE_PROJECTS()] if self.request.method == "DELETE" else []
        return [*super().get_permissions(), *extra]

    def records(self) -> QuerySet[Project]:
        return _projects()

    def change(self, request: Request, record: Project, data: dict[str, Any]) -> None:
        services.update_project(_actor(request), record, data, request=request)


@extend_schema_view(
    post=extend_schema(
        operation_id="masterProjectsArchive",
        request=None,
        responses={200: ProjectSerializer},
    )
)
class ProjectArchiveView(_ArchiveView[Project]):
    permission_classes = [_READ, _DELETE_PROJECTS]
    output = ProjectSerializer

    def records(self) -> QuerySet[Project]:
        return _projects()


@extend_schema_view(
    post=extend_schema(
        operation_id="masterProjectsRestore",
        request=None,
        responses={200: ProjectSerializer},
    )
)
class ProjectRestoreView(ProjectArchiveView):
    archive = False
