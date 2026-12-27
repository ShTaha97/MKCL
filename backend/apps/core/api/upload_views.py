"""Chunked upload (under /api/v1/uploads/). Any signed-in user may upload."""

import uuid
from typing import Any, cast

from django.conf import settings
from django.utils.translation import gettext_lazy as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.core import files, uploads
from apps.core.models import FileKind, StoredFile


class UploadStartSerializer(serializers.Serializer[Any]):
    name = serializers.CharField(max_length=1024)
    size = serializers.IntegerField(min_value=1)
    sha256 = serializers.RegexField(r"^[0-9a-fA-F]{64}$")
    kind = serializers.ChoiceField(choices=FileKind.choices)

    def validate_name(self, value: str) -> str:
        name = files.clean_name(value)
        if not name:
            raise serializers.ValidationError(_("This is not a usable file name."))
        return name

    def validate_size(self, value: int) -> int:
        if value > settings.MKCL_UPLOAD_MAX_BYTES:
            raise serializers.ValidationError(
                _("The file is too large."), code="file_too_large"
            )
        return value

    def validate_sha256(self, value: str) -> str:
        return value.lower()


class UploadSessionSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    part_size = serializers.IntegerField()
    part_count = serializers.IntegerField()
    expires_at = serializers.DateTimeField()


class UploadProgressSerializer(serializers.Serializer[Any]):
    received = serializers.IntegerField(help_text="Number of parts received.")


class StoredFileSerializer(serializers.ModelSerializer[StoredFile]):
    class Meta:
        model = StoredFile
        fields = ["id", "name", "size", "sha256", "content_type", "kind"]
        read_only_fields = fields


class UploadResultSerializer(serializers.Serializer[Any]):
    file = StoredFileSerializer()


class UploadCreateView(APIView):
    @extend_schema(
        operation_id="uploadsCreate",
        request=UploadStartSerializer,
        responses={201: UploadSessionSerializer},
    )
    def post(self, request: Request) -> Response:
        serializer = UploadStartSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        session = uploads.start_upload(
            cast(User, request.user), **serializer.validated_data
        )
        body = UploadSessionSerializer(
            {
                "id": session.pk,
                "part_size": session.part_size,
                "part_count": session.part_count,
                "expires_at": uploads.expires_at(session),
            }
        )
        return Response(body.data, status=status.HTTP_201_CREATED)


class UploadPartView(APIView):
    # The body is raw bytes, read from the stream: never parsed as a form.
    parser_classes = []

    @extend_schema(
        operation_id="uploadsPartUpdate",
        request={"application/octet-stream": OpenApiTypes.BINARY},
        responses={200: UploadProgressSerializer},
    )
    def put(self, request: Request, pk: uuid.UUID, index: int) -> Response:
        user = cast(User, request.user)
        session = uploads.get_session(user, pk)
        # One byte more than allowed is enough to know that it is too large.
        stream = request.stream
        data: bytes = stream.read(session.part_size + 1) if stream else b""
        if len(data) > session.part_size:
            raise uploads.UploadPartSize()
        received = uploads.receive_part(user, pk, index, data)
        return Response(UploadProgressSerializer({"received": received}).data)


class UploadCompleteView(APIView):
    @extend_schema(
        operation_id="uploadsComplete",
        request=None,
        responses={200: UploadResultSerializer, 201: UploadResultSerializer},
    )
    def post(self, request: Request, pk: uuid.UUID) -> Response:
        stored, created = uploads.complete_upload(cast(User, request.user), pk)
        return Response(
            UploadResultSerializer({"file": stored}).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )
