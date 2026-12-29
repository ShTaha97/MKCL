"""The concrete API's own error codes. The frontend shows each code's text."""

from typing import Any

from django.utils.translation import gettext_lazy as _
from rest_framework import status
from rest_framework.exceptions import APIException, ErrorDetail, ValidationError


def field_error(name: str, code: str, message: Any) -> ValidationError:
    return ValidationError({name: [ErrorDetail(str(message), code=code)]})


class _Conflict(APIException):
    status_code = status.HTTP_409_CONFLICT


class WrongState(_Conflict):
    default_code = "pour_wrong_state"
    default_detail = _("The pour is not at the step this needs. Refresh it.")


class AgeNotDue(_Conflict):
    default_code = "age_not_due"
    default_detail = _("This age is not due yet. An engineer can open it early.")


class AgeNotExtracted(_Conflict):
    default_code = "age_not_extracted"
    default_detail = _("Take this age's specimens out of the tank first.")


class AgeNotCrushed(_Conflict):
    default_code = "age_not_crushed"
    default_detail = _("Every specimen of this age needs its results first.")


class ResultsLocked(_Conflict):
    default_code = "results_locked"
    default_detail = _(
        "The report has been sent. Send it back for correction to change results."
    )


class ReportWrongStatus(_Conflict):
    default_code = "report_wrong_status"
    default_detail = _("The report is not at the step this needs. Refresh it.")
