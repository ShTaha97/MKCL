"""Roles and who holds them (under /api/v1/access/)."""

from typing import cast

from django.db.models import Count, QuerySet
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.access import services
from apps.access.checks import requires
from apps.access.models import Permission, Role, RoleAssignment
from apps.accounts.models import User

from .serializers import (
    PermissionSerializer,
    RoleSerializer,
    RoleWriteSerializer,
    UserRolesSerializer,
)


def _roles() -> QuerySet[Role]:
    return Role.objects.annotate(user_count=Count("assignments")).prefetch_related(
        "permissions"
    )


def _role_data(pk: int) -> dict[str, object]:
    return RoleSerializer(get_object_or_404(_roles(), pk=pk)).data


class PermissionListView(APIView):
    permission_classes = [requires("admin.roles.manage")]
    pagination_class = None

    @extend_schema(
        operation_id="accessPermissionsList",
        responses={200: PermissionSerializer(many=True)},
    )
    def get(self, request: Request) -> Response:
        # Sorted here: the database collation ignores punctuation.
        permissions = sorted(
            Permission.objects.filter(is_active=True), key=lambda p: p.code
        )
        return Response(PermissionSerializer(permissions, many=True).data)


class RoleListView(APIView):
    permission_classes = [requires("admin.roles.manage")]
    pagination_class = None

    @extend_schema(
        operation_id="accessRolesList", responses={200: RoleSerializer(many=True)}
    )
    def get(self, request: Request) -> Response:
        roles = sorted(_roles(), key=lambda role: role.name_en)
        return Response(RoleSerializer(roles, many=True).data)

    @extend_schema(
        operation_id="accessRolesCreate",
        request=RoleWriteSerializer,
        responses={201: RoleSerializer},
    )
    def post(self, request: Request) -> Response:
        serializer = RoleWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        role = services.save_role(
            cast("User", request.user),
            None,
            cast("services.RoleData", serializer.validated_data),
            request=request,
        )
        return Response(_role_data(role.pk), status=status.HTTP_201_CREATED)


class RoleDetailView(APIView):
    permission_classes = [requires("admin.roles.manage")]

    @extend_schema(operation_id="accessRolesRetrieve", responses={200: RoleSerializer})
    def get(self, request: Request, pk: int) -> Response:
        return Response(_role_data(pk))

    @extend_schema(
        operation_id="accessRolesUpdate",
        request=RoleWriteSerializer(partial=True),
        responses={200: RoleSerializer},
    )
    def patch(self, request: Request, pk: int) -> Response:
        role = get_object_or_404(Role, pk=pk)
        serializer = RoleWriteSerializer(role, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        services.save_role(
            cast("User", request.user),
            role,
            cast("services.RoleData", serializer.validated_data),
            request=request,
        )
        return Response(_role_data(pk))

    @extend_schema(operation_id="accessRolesDestroy", responses={204: None})
    def delete(self, request: Request, pk: int) -> Response:
        role = get_object_or_404(Role, pk=pk)
        services.delete_role(cast("User", request.user), role, request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class UserRolesView(APIView):
    permission_classes = [requires("admin.users.manage")]

    @extend_schema(
        operation_id="accessUserRolesRetrieve", responses={200: UserRolesSerializer}
    )
    def get(self, request: Request, pk: int) -> Response:
        return self._respond(get_object_or_404(User, pk=pk))

    @extend_schema(
        operation_id="accessUserRolesUpdate",
        request=UserRolesSerializer,
        responses={200: UserRolesSerializer},
    )
    def put(self, request: Request, pk: int) -> Response:
        user = get_object_or_404(User, pk=pk)
        serializer = UserRolesSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.set_user_roles(
            cast("User", request.user),
            user,
            serializer.validated_data["roles"],
            request=request,
        )
        return self._respond(user)

    def _respond(self, user: User) -> Response:
        ids = RoleAssignment.objects.filter(user=user).order_by("role_id")
        return Response({"roles": list(ids.values_list("role_id", flat=True))})
