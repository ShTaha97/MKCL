"""The compaction API's own error codes. The frontend shows each code's text."""

from typing import Any

from django.utils.translation import gettext_lazy as _
from rest_framework import status
from rest_framework.exceptions import APIException, ErrorDetail, ValidationError


def field_error(name: str, code: str, message: Any) -> ValidationError:
    return ValidationError({name: [ErrorDetail(str(message), code=code)]})


class _Conflict(APIException):
    status_code = status.HTTP_409_CONFLICT


class WrongState(_Conflict):
    default_code = "compaction_wrong_state"
    default_detail = _("The request is not at the step this needs. Refresh it.")


class Unpaid(_Conflict):
    default_code = "compaction_unpaid"
    default_detail = _("The request is assigned only once it is paid.")


class NotYours(APIException):
    status_code = status.HTTP_403_FORBIDDEN
    default_code = "compaction_not_yours"
    default_detail = _("This test is assigned to another technician.")


class PhotoLimit(_Conflict):
    default_code = "compaction_photo_limit"
    default_detail = _("A point keeps at most three photos.")
