"""The samples API's own error codes. The frontend shows each code's text."""

from typing import Any

from django.utils.translation import gettext_lazy as _
from rest_framework import status
from rest_framework.exceptions import APIException, ErrorDetail, ValidationError


def field_error(name: str, code: str, message: Any) -> ValidationError:
    return ValidationError({name: [ErrorDetail(str(message), code=code)]})


class WrongState(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "sample_wrong_state"
    default_detail = _("The sample is not at the step this needs. Refresh it.")


class NotReceived(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "sample_not_received"
    default_detail = _("The sample has not been received at the lab yet.")
