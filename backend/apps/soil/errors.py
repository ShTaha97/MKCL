"""The soil API's own error codes. The frontend shows each code's Arabic text."""

from typing import Any

from django.utils.translation import gettext_lazy as _
from rest_framework import status
from rest_framework.exceptions import APIException, ErrorDetail, ValidationError


def field_error(name: str, code: str, message: Any) -> ValidationError:
    return ValidationError({name: [ErrorDetail(str(message), code=code)]})


class TransitionInvalid(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "stage_transition_invalid"
    default_detail = _("The project cannot move to that stage from its stage.")


class TransitionNotManual(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "stage_transition_not_manual"
    default_detail = _(
        "This stage changes through its own action: dispatch, the driller's "
        "log, or the report steps."
    )


class StageNotAllowed(APIException):
    status_code = status.HTTP_403_FORBIDDEN
    default_code = "stage_not_allowed"
    default_detail = _("You do not hold the permission for this stage.")


class StageChanged(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "stage_changed"
    default_detail = _("The project's stage has changed. Refresh and try again.")


class AlreadyDelivered(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "already_delivered"
    default_detail = _("This project has already been delivered.")


class DeedMissing(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "deed_missing"
    default_detail = _("No deed is attached to this project.")


class PlotMissing(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "plot_missing"
    default_detail = _("No plot is linked to this project.")


class PlotsUnapproved(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "dispatch_plots_unapproved"
    default_detail = _("Approve the plots of every stop before the dispatch.")


class DispatchEmpty(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "dispatch_empty"
    default_detail = _("There are no stops to approve.")


class PaymentRequired(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "payment_required"
    default_detail = _("An unpaid project does not enter the dispatch.")


class NotSchedulable(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "not_schedulable"
    default_detail = _("Only a project at the scheduling stage can be scheduled.")


class AlreadyScheduled(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "already_scheduled"
    default_detail = _("This project already has a stop on the board.")


class RigOff(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "rig_off"
    default_detail = _("This rig is disabled for the day. Use another rig.")


class StopNotWaiting(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "stop_not_waiting"
    default_detail = _("This stop is not on the waiting list.")


class StopNotOnBoard(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "stop_not_on_board"
    default_detail = _("This stop is not on a lane of the board.")


class StopVisited(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "stop_visited"
    default_detail = _("The driller has already reached this stop.")


class DispatchNotApproved(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "dispatch_not_approved"
    default_detail = _("This day's dispatch is not approved yet.")


class LogNotOpen(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "log_not_open"
    default_detail = _("The log has been sent for review and cannot change.")


class NotOnHold(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "not_on_hold"
    default_detail = _("This site is not on hold.")


# Office (P7) ----------------------------------------------------------------


class LogNotReviewable(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "log_not_reviewable"
    default_detail = _("The driller has not sent this log for review yet.")


class SamplesPending(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "samples_pending"
    default_detail = _("The log waits for the requested samples.")


class NotSamplesHold(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "not_samples_hold"
    default_detail = _("No samples were requested for this log.")


class DescriptionIncomplete(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "description_incomplete"
    default_detail = _("Describe every layer before approving the log.")


class RecommendationsMissing(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "recommendations_missing"
    default_detail = _("The log has not been approved with its recommendations.")


class RecommendationsFrozen(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "recommendations_frozen"
    default_detail = _("The summary was frozen at final approval.")


class CalculationRequired(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "calculation_required"
    default_detail = _(
        "Compute at least one settlement footing or upload its Excel file first."
    )


class RockFileRequired(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "rock_file_required"
    default_detail = _("A rock foundation needs the uploaded calculation file.")


class NotTheWriter(APIException):
    status_code = status.HTTP_403_FORBIDDEN
    default_code = "report_not_writer"
    default_detail = _("Only the assigned writer uploads this report.")


class ReportMissing(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "report_missing"
    default_detail = _("No report has been uploaded for this project yet.")


class ReportNotIssued(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "report_not_issued"
    default_detail = _("The report has not been issued yet.")
