"""Managing accounts (under /api/v1/users/, D-071..D-074). There is no delete."""

from typing import Any, cast

from django.db.models import Q, QuerySet
from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import status
from rest_framework.generics import ListAPIView
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.access.checks import requires
from apps.access.services import roles_with_assignability
from apps.accounts import services
from apps.accounts.models import User

from .admin_serializers import (
    RoleOptionSerializer,
    TemporaryPasswordSerializer,
    UserAdminSerializer,
    UserCreatedSerializer,
    UserCreateSerializer,
    UserFilterSerializer,
    UserUpdateSerializer,
)

_MANAGE = requires("admin.users.manage")


def _actor(request: Request) -> User:
    return cast("User", request.user)


def _user(pk: int) -> User:
    return get_object_or_404(User.objects.prefetch_related("roles__permissions"), pk=pk)


def _user_data(request: Request, pk: int) -> dict[str, Any]:
    serializer = UserAdminSerializer(_user(pk), context={"request": request})
    return dict(serializer.data)


@extend_schema_view(
    get=extend_schema(operation_id="usersList", parameters=[UserFilterSerializer])
)
@method_decorator(never_cache, name="dispatch")
class UserListView(ListAPIView[User]):
    permission_classes = [_MANAGE]
    serializer_class = UserAdminSerializer

    def get_queryset(self) -> QuerySet[User]:
        filters = UserFilterSerializer(data=self.request.query_params)
        filters.is_valid(raise_exception=True)
        wanted = filters.validated_data

        users = User.objects.prefetch_related("roles__permissions").order_by("username")
        if q := wanted.get("q"):
            users = users.filter(
                Q(username__icontains=q)
                | Q(display_name__icontains=q)
                | Q(email__icontains=q)
                | Q(mobile__icontains=q)
            )
        if active := wanted.get("active"):
            users = users.filter(is_active=active == "true")
        return users

    @extend_schema(
        operation_id="usersCreate",
        request=UserCreateSerializer,
        responses={201: UserCreatedSerializer},
    )
    def post(self, request: Request) -> Response:
        serializer = UserCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        details = dict(serializer.validated_data)
        username = details.pop("username")
        roles = details.pop("roles", [])
        user, password = services.create_user(
            _actor(request),
            username,
            cast("services.UserDetails", details),
            roles,
            request=request,
        )
        return Response(
            {"user": _user_data(request, user.pk), "temporary_password": password},
            status=status.HTTP_201_CREATED,
        )


class UserDetailView(APIView):
    permission_classes = [_MANAGE]

    @extend_schema(operation_id="usersRetrieve", responses={200: UserAdminSerializer})
    def get(self, request: Request, pk: int) -> Response:
        return Response(_user_data(request, pk))

    @extend_schema(
        operation_id="usersUpdate",
        request=UserUpdateSerializer(partial=True),
        responses={200: UserAdminSerializer},
    )
    def patch(self, request: Request, pk: int) -> Response:
        user = _user(pk)
        serializer = UserUpdateSerializer(user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        services.update_user(
            _actor(request),
            user,
            cast("services.UserDetails", serializer.validated_data),
            request=request,
        )
        return Response(_user_data(request, pk))


class UserSuspendView(APIView):
    permission_classes = [_MANAGE]

    @extend_schema(
        operation_id="usersSuspend",
        request=None,
        responses={200: UserAdminSerializer},
    )
    def post(self, request: Request, pk: int) -> Response:
        services.suspend_user(_actor(request), _user(pk), request=request)
        return Response(_user_data(request, pk))


class UserReactivateView(APIView):
    permission_classes = [_MANAGE]

    @extend_schema(
        operation_id="usersReactivate",
        request=None,
        responses={200: UserAdminSerializer},
    )
    def post(self, request: Request, pk: int) -> Response:
        services.reactivate_user(_actor(request), _user(pk), request=request)
        return Response(_user_data(request, pk))


@method_decorator(never_cache, name="dispatch")
class UserTemporaryPasswordView(APIView):
    permission_classes = [_MANAGE]

    @extend_schema(
        operation_id="usersTemporaryPassword",
        request=None,
        responses={200: TemporaryPasswordSerializer},
    )
    def post(self, request: Request, pk: int) -> Response:
        password = services.issue_temporary_password(
            _actor(request), _user(pk), request=request
        )
        return Response({"temporary_password": password})


class RoleOptionsView(APIView):
    permission_classes = [_MANAGE]
    pagination_class = None

    @extend_schema(
        operation_id="usersRoleOptions",
        responses={200: RoleOptionSerializer(many=True)},
    )
    def get(self, request: Request) -> Response:
        options = [
            {
                "id": role.pk,
                "name_en": role.name_en,
                "name_ar": role.name_ar,
                "assignable": assignable,
            }
            for role, assignable in roles_with_assignability(_actor(request))
        ]
        return Response(RoleOptionSerializer(options, many=True).data)
