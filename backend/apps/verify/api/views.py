"""The verification API (under /api/v1/verify/).

Public, no sign-in: `<token>/` and `<token>/download/` (D-013), and the image of
an active photo. The photo admin needs `barcode.verify_photos.manage` (D-115).
"""

from typing import Any, cast

from django.http.response import HttpResponseBase
from django.shortcuts import get_object_or_404
from django.utils.translation import gettext_lazy as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.serializers import Serializer
from rest_framework.views import APIView

from apps.access.checks import has_code, requires
from apps.accounts.models import User
from apps.core import files
from apps.verify import services
from apps.verify.models import VerifyPhoto

from .serializers import (
    PhotoCreateSerializer,
    PhotoOrderSerializer,
    PhotoSerializer,
    PhotoUpdateSerializer,
    VerifiedSerializer,
)

MANAGE = "barcode.verify_photos.manage"
_MANAGE = requires(MANAGE)

NOT_FOUND_DETAIL = _("We found no approved report with this code.")
THROTTLED_DETAIL = _("Too many attempts from this device. Try again in an hour.")

_ERROR = OpenApiResponse(description="{code, detail}")


def _validated(serializer_class: type[Serializer[Any]], data: Any) -> dict[str, Any]:
    serializer = serializer_class(data=data)
    serializer.is_valid(raise_exception=True)
    return cast("dict[str, Any]", serializer.validated_data)


def _throttled() -> Response:
    return Response(
        {"code": "verify_throttled", "detail": str(THROTTLED_DETAIL)},
        status=status.HTTP_429_TOO_MANY_REQUESTS,
        headers={"Retry-After": str(services.seconds_to_next_hour())},
    )


def _not_found() -> Response:
    return Response(
        {"code": "verify_not_found", "detail": str(NOT_FOUND_DETAIL)},
        status=status.HTTP_404_NOT_FOUND,
    )


def lookup(request: Request, token: str) -> services.PublicDocument | Response:
    """The document, or the refusal to send: throttled (429) or not found (404)."""
    ip = services.client_ip(request)
    if services.is_blocked(ip):
        return _throttled()
    document = services.find(token)
    if document is None:
        services.count_miss(ip)
        return _not_found()
    return document


def photo_entries() -> list[dict[str, Any]]:
    return [
        {"id": photo.pk, "alt": photo.alt, "url": image_url(photo)}
        for photo in services.active_photos()
    ]


def image_url(photo: VerifyPhoto) -> str:
    return f"/api/v1/verify/photos/{photo.pk}/image/"


class _PublicView(APIView):
    # Nobody signs in here; no session is read.
    authentication_classes = []
    permission_classes = [AllowAny]


class VerifyView(_PublicView):
    @extend_schema(
        operation_id="verifyRetrieve",
        auth=[],
        responses={200: VerifiedSerializer, 404: _ERROR, 429: _ERROR},
        summary="What a verification code proves (public)",
    )
    def get(self, request: Request, token: str) -> Response:
        found = lookup(request, token)
        if isinstance(found, Response):
            return found
        data = {
            "number": found.number,
            "type": found.type_name,
            "project": found.project_name,
            "customer": found.customer_name,
            "approved_on": found.approved_on,
            "is_trial": found.is_trial,
            "download_url": (
                f"/api/v1/verify/{token}/download/" if found.file else None
            ),
            "details": [
                {"name": name, "value": value} for name, value in found.details
            ],
            "photos": photo_entries(),
        }
        return Response(VerifiedSerializer(data).data)


class VerifyDownloadView(_PublicView):
    @extend_schema(
        operation_id="verifyDownload",
        auth=[],
        responses={
            (200, "application/pdf"): OpenApiTypes.BINARY,
            404: _ERROR,
            429: _ERROR,
        },
        summary="The approved, stamped copy (public, never cached)",
    )
    def get(self, request: Request, token: str) -> HttpResponseBase:
        found = lookup(request, token)
        if isinstance(found, Response):
            return found
        if found.file is None:
            return _not_found()
        return files.stream_file(found.file, filename=found.filename, inline=True)


class PhotoImageView(APIView):
    """Public for active photos; the photo managers also see hidden ones."""

    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="verifyPhotosImage",
        auth=[],
        responses={(200, "image/*"): OpenApiTypes.BINARY, 404: _ERROR},
    )
    def get(self, request: Request, pk: int) -> HttpResponseBase:
        photo = VerifyPhoto.objects.select_related("file").filter(pk=pk).first()
        if photo is None or not (photo.is_active or has_code(request.user, MANAGE)):
            raise NotFound(_("Not found."), code="not_found")
        return files.stream_file(photo.file, inline=True)


class PhotoListView(APIView):
    permission_classes = [_MANAGE]

    @extend_schema(
        operation_id="verifyPhotosList", responses={200: PhotoSerializer(many=True)}
    )
    def get(self, request: Request) -> Response:
        photos = VerifyPhoto.objects.select_related("file")
        return Response(PhotoSerializer(photos, many=True).data)

    @extend_schema(
        operation_id="verifyPhotosCreate",
        request=PhotoCreateSerializer,
        responses={201: PhotoSerializer},
    )
    def post(self, request: Request) -> Response:
        data = _validated(PhotoCreateSerializer, request.data)
        photo = services.add_photo(
            cast("User", request.user),
            data["file"],
            alt=data["alt"],
            is_active=data["is_active"],
            request=request,
        )
        return Response(PhotoSerializer(photo).data, status=status.HTTP_201_CREATED)


class PhotoDetailView(APIView):
    permission_classes = [_MANAGE]

    @extend_schema(
        operation_id="verifyPhotosUpdate",
        request=PhotoUpdateSerializer,
        responses={200: PhotoSerializer},
    )
    def patch(self, request: Request, pk: int) -> Response:
        photo = get_object_or_404(VerifyPhoto, pk=pk)
        data = _validated(PhotoUpdateSerializer, request.data)
        photo = services.update_photo(
            cast("User", request.user),
            photo,
            alt=data.get("alt"),
            is_active=data.get("is_active"),
            request=request,
        )
        return Response(PhotoSerializer(photo).data)

    @extend_schema(operation_id="verifyPhotosDestroy", responses={204: None})
    def delete(self, request: Request, pk: int) -> Response:
        photo = get_object_or_404(VerifyPhoto, pk=pk)
        services.delete_photo(cast("User", request.user), photo, request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class PhotoOrderView(APIView):
    permission_classes = [_MANAGE]

    @extend_schema(
        operation_id="verifyPhotosOrder",
        request=PhotoOrderSerializer,
        responses={200: PhotoSerializer(many=True)},
    )
    def post(self, request: Request) -> Response:
        data = _validated(PhotoOrderSerializer, request.data)
        photos = services.reorder_photos(
            cast("User", request.user), data["ids"], request=request
        )
        return Response(PhotoSerializer(photos, many=True).data)
