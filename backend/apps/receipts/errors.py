"""The receipts API's own error codes. The frontend shows each code's text."""

from typing import Any

from django.utils.translation import gettext_lazy as _
from rest_framework import status
from rest_framework.exceptions import APIException, ErrorDetail, ValidationError


def field_error(name: str, code: str, message: Any) -> ValidationError:
    return ValidationError({name: [ErrorDetail(str(message), code=code)]})


class _Conflict(APIException):
    status_code = status.HTTP_409_CONFLICT


class WrongState(_Conflict):
    default_code = "receipt_wrong_state"
    default_detail = _("The request is not at the step this needs. Refresh it.")


class SummaryUnconfirmed(_Conflict):
    default_code = "summary_unconfirmed"
    default_detail = _("The distributor confirms the typed summary first.")


class NotYourVisit(APIException):
    status_code = status.HTTP_403_FORBIDDEN
    default_code = "receipt_not_yours"
    default_detail = _("This visit is assigned to another technician.")


class ReceiptApproved(_Conflict):
    default_code = "receipt_approved"
    default_detail = _("The letter has been approved and cannot change.")


class RecheckNotAllowed(_Conflict):
    default_code = "recheck_not_allowed"
    default_detail = _(
        "A re-receipt is made only after an objection or a short level, once."
    )


class NoMismatch(_Conflict):
    default_code = "no_mismatch"
    default_detail = _("The bottom matches the report's base.")


class NoRecommendations(_Conflict):
    default_code = "recommendations_missing"
    default_detail = _("The log has not been approved with its recommendations.")
