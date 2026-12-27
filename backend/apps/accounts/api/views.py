"""Sign-in, sign-out, "who am I" and password change (under /api/v1/auth/).

DRF views are CSRF-exempt and check the token only for signed-in users, so the
unsafe ones here are wrapped in `csrf_protect` as well.
"""

from typing import cast

from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.hashers import make_password
from django.contrib.auth.models import AnonymousUser
from django.db import transaction
from django.utils.decorators import method_decorator
from django.utils.translation import gettext_lazy as _
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.exceptions import APIException, Throttled, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts import services, sessions, throttling
from apps.accounts.models import User
from apps.core import audit

from .serializers import (
    CurrentUserSerializer,
    LoginSerializer,
    PasswordChangeSerializer,
)


class InvalidCredentials(APIException):
    """One answer for every failed sign-in, so accounts cannot be probed."""

    status_code = status.HTTP_400_BAD_REQUEST
    default_code = "invalid_credentials"
    default_detail = _("The username or password is incorrect.")


@method_decorator(ensure_csrf_cookie, name="dispatch")
class CsrfView(APIView):
    """Sets the CSRF cookie that the frontend echoes on unsafe requests."""

    authentication_classes = []
    permission_classes = [AllowAny]

    @extend_schema(operation_id="authCsrf", auth=[], responses={204: None})
    def get(self, request: Request) -> Response:
        return Response(status=status.HTTP_204_NO_CONTENT)


@method_decorator(csrf_protect, name="dispatch")
class LoginView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="authLogin",
        auth=[],
        request=LoginSerializer,
        responses={200: CurrentUserSerializer},
    )
    def post(self, request: Request) -> Response:
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        identifier: str = serializer.validated_data["login"]
        password: str = serializer.validated_data["password"]
        ip: str = request.META.get("REMOTE_ADDR", "")

        try:
            user = User.objects.get_by_login(identifier)
        except User.DoesNotExist:
            user = None

        # Refused attempts are not recorded: the lockout was, when it started.
        wait = throttling.check(identifier, ip, user)
        if wait is not None:
            raise Throttled(wait=wait)

        if user is None:
            make_password(password)  # costs what a real check costs
            valid = False
        else:
            valid = user.check_password(password)
        if user is None or not (
            valid and user.is_active and user.has_usable_password()
        ):
            locked_for = throttling.record_failure(identifier, ip, user)
            audit.record(
                "auth.login.failed",
                actor=AnonymousUser(),
                request=request,
                target=user,
                meta={"login": identifier},
            )
            if locked_for is not None:
                audit.record(
                    "auth.login.throttled",
                    actor=AnonymousUser(),
                    request=request,
                    target=user,
                    meta={"login": identifier, "retry_after": locked_for},
                )
            raise InvalidCredentials

        with transaction.atomic():
            login(request._request, user)
            audit.record(
                "auth.login.succeeded",
                actor=user,
                request=request,
                target=user,
                meta={"login": identifier},
            )
        throttling.record_success(identifier, ip, user)
        return Response(CurrentUserSerializer(user).data)


@method_decorator(csrf_protect, name="dispatch")
class LogoutView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(operation_id="authLogout", request=None, responses={204: None})
    def post(self, request: Request) -> Response:
        # Recorded first: signing out forgets who it was.
        if request.user.is_authenticated:
            audit.record("auth.logout", request=request)
        logout(request._request)
        return Response(status=status.HTTP_204_NO_CONTENT)


@method_decorator(never_cache, name="dispatch")
class MeView(APIView):
    """Who is signed in; 204 for a visitor, which is not an error (D-079)."""

    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="authMe",
        responses={200: CurrentUserSerializer, 204: None},
    )
    def get(self, request: Request) -> Response:
        if not request.user.is_authenticated:
            return Response(status=status.HTTP_204_NO_CONTENT)
        return Response(CurrentUserSerializer(request.user).data)


@method_decorator(csrf_protect, name="dispatch")
class PasswordChangeView(APIView):
    @extend_schema(
        operation_id="authPasswordChange",
        request=PasswordChangeSerializer,
        responses={200: CurrentUserSerializer},
    )
    def post(self, request: Request) -> Response:
        user = cast("User", request.user)
        # Guesses at the current password count like failed sign-ins, so a
        # hijacked session cannot try passwords without limit.
        ip: str = request.META.get("REMOTE_ADDR", "")
        wait = throttling.check(user.username, ip, user)
        if wait is not None:
            raise Throttled(wait=wait)

        serializer = PasswordChangeSerializer(user, data=request.data)
        if not serializer.is_valid():
            if "current_password" in serializer.errors:
                locked_for = throttling.record_failure(user.username, ip, user)
                audit.record(
                    "auth.password.change_failed", request=request, target=user
                )
                if locked_for is not None:
                    audit.record(
                        "auth.login.throttled",
                        request=request,
                        target=user,
                        meta={
                            "login": user.username,
                            "retry_after": locked_for,
                            "via": "password_change",
                        },
                    )
            raise ValidationError(serializer.errors)

        services.set_password(
            user,
            serializer.validated_data["new_password"],
            temporary=False,
            request=request,
        )
        update_session_auth_hash(request._request, user)
        sessions.keep_after_password_change(request._request, user)
        return Response(CurrentUserSerializer(user).data)
