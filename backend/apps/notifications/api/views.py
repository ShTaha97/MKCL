"""The signed-in user's own notifications (under /api/v1/notifications/)."""

from typing import cast

from django.db.models import QuerySet
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.notifications.models import Notification

from .serializers import (
    NotificationSerializer,
    ReadAllSerializer,
    UnreadCountSerializer,
)


def _mine(request: Request) -> QuerySet[Notification]:
    return Notification.objects.filter(recipient=cast("User", request.user))


class NotificationListView(APIView):
    pagination_class = None

    @extend_schema(
        operation_id="notificationsList",
        responses={200: NotificationSerializer(many=True)},
    )
    def get(self, request: Request) -> Response:
        return Response(NotificationSerializer(_mine(request), many=True).data)


class UnreadCountView(APIView):
    @extend_schema(
        operation_id="notificationsUnreadCount",
        responses={200: UnreadCountSerializer},
    )
    def get(self, request: Request) -> Response:
        unread = _mine(request).filter(read_at__isnull=True).count()
        return Response({"unread": unread})


class ReadAllView(APIView):
    @extend_schema(
        operation_id="notificationsReadAll",
        request=ReadAllSerializer,
        responses={204: None},
    )
    def post(self, request: Request) -> Response:
        body = ReadAllSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        unread = _mine(request).filter(read_at__isnull=True)
        up_to: int | None = body.validated_data.get("up_to")
        if up_to is not None:
            # Only what the screen showed; anything newer stays unread.
            unread = unread.filter(pk__lte=up_to)
        unread.update(read_at=timezone.now())
        return Response(status=status.HTTP_204_NO_CONTENT)
