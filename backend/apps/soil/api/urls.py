import datetime

from django.urls import path, register_converter

from . import office, views


class DateConverter:
    """YYYY-MM-DD; an impossible date does not match (404)."""

    regex = r"\d{4}-\d{2}-\d{2}"

    def to_python(self, value: str) -> datetime.date:
        return datetime.date.fromisoformat(value)

    def to_url(self, value: datetime.date) -> str:
        return value.isoformat()


register_converter(DateConverter, "isodate")

P = "projects/<int:pk>/"

urlpatterns = [
    path("projects/", views.ProjectListView.as_view(), name="soil-projects"),
    path(P, views.ProjectDetailView.as_view(), name="soil-project"),
    path(f"{P}stage/", views.StageView.as_view(), name="soil-project-stage"),
    path(f"{P}deliver/", views.DeliverView.as_view(), name="soil-project-deliver"),
    path(f"{P}location/", views.LocationView.as_view(), name="soil-project-location"),
    path(f"{P}deed/", views.DeedView.as_view(), name="soil-project-deed"),
    path(f"{P}deed/read/", views.DeedReadView.as_view(), name="soil-deed-read"),
    path(
        f"{P}deed/confirm/", views.DeedConfirmView.as_view(), name="soil-deed-confirm"
    ),
    path(f"{P}plot/link/", views.PlotLinkView.as_view(), name="soil-plot-link"),
    path(
        f"{P}plot/approve/", views.PlotApproveView.as_view(), name="soil-plot-approve"
    ),
    path(f"{P}plot/return/", views.PlotReturnView.as_view(), name="soil-plot-return"),
    path(
        f"{P}hold/resolve/", views.HoldResolveView.as_view(), name="soil-hold-resolve"
    ),
    path("geo/convert/", views.GeoConvertView.as_view(), name="soil-geo-convert"),
    path(
        "inbox/<int:pk>/convert/",
        views.InboxConvertView.as_view(),
        name="soil-inbox-convert",
    ),
    path("rigs/", views.RigListView.as_view(), name="soil-rigs"),
    path("rigs/<int:pk>/", views.RigDetailView.as_view(), name="soil-rig"),
    path("drillers/", views.DrillerListView.as_view(), name="soil-drillers"),
    path("engineers/", views.EngineerListView.as_view(), name="soil-engineers"),
    path(
        "dispatch/<isodate:day>/", views.BoardView.as_view(), name="soil-dispatch-day"
    ),
    path(
        "dispatch/<isodate:day>/approve/",
        views.BoardApproveView.as_view(),
        name="soil-dispatch-approve",
    ),
    path(
        "dispatch/lanes/<int:pk>/off/",
        views.LaneOffView.as_view(),
        name="soil-lane-off",
    ),
    path(
        "dispatch/lanes/<int:pk>/stops/",
        views.LaneStopsView.as_view(),
        name="soil-lane-stops",
    ),
    path("dispatch/stops/<int:pk>/", views.StopDetailView.as_view(), name="soil-stop"),
    path(
        "dispatch/stops/<int:pk>/move/",
        views.StopMoveView.as_view(),
        name="soil-stop-move",
    ),
    path(
        "dispatch/stops/<int:pk>/swap/",
        views.StopSwapView.as_view(),
        name="soil-stop-swap",
    ),
    path(
        "dispatch/stops/<int:pk>/remove/",
        views.StopRemoveView.as_view(),
        name="soil-stop-remove",
    ),
    path(
        "dispatch/stops/<int:pk>/place/",
        views.StopPlaceView.as_view(),
        name="soil-stop-place",
    ),
    path("field/route/", views.RouteView.as_view(), name="soil-field-route"),
    path(
        "field/stops/<int:pk>/arrived/",
        views.ArrivedView.as_view(),
        name="soil-field-arrived",
    ),
    path(
        "field/stops/<int:pk>/problem/",
        views.ProblemView.as_view(),
        name="soil-field-problem",
    ),
    path("field/logs/<int:pk>/", views.LogView.as_view(), name="soil-log"),
    path(
        "field/logs/<int:pk>/photos/",
        views.LogPhotosView.as_view(),
        name="soil-log-photos",
    ),
    path(
        "field/logs/<int:pk>/photos/<int:photo>/",
        views.LogPhotoDownloadView.as_view(),
        name="soil-log-photo",
    ),
    path(
        "field/logs/<int:pk>/boreholes/",
        views.LogBoreholesView.as_view(),
        name="soil-log-boreholes",
    ),
    path(
        "field/logs/<int:pk>/submit/",
        views.LogSubmitView.as_view(),
        name="soil-log-submit",
    ),
    # Office (Phase 7)
    path(f"{P}description/", office.DescriptionView.as_view(), name="soil-description"),
    path(
        f"{P}description/copy/",
        office.DescriptionCopyView.as_view(),
        name="soil-description-copy",
    ),
    path(
        f"{P}samples/request/",
        office.SamplesRequestView.as_view(),
        name="soil-samples-request",
    ),
    path(
        f"{P}samples/arrived/",
        office.SamplesArrivedView.as_view(),
        name="soil-samples-arrived",
    ),
    path(
        f"{P}log/parse-message/",
        office.ParseMessageView.as_view(),
        name="soil-log-parse",
    ),
    path(f"{P}log/approve/", office.LogApproveView.as_view(), name="soil-log-approve"),
    path(f"{P}log-sheet/", office.LogSheetView.as_view(), name="soil-log-sheet"),
    path(
        f"{P}recommendations/",
        office.RecommendationsView.as_view(),
        name="soil-recommendations",
    ),
    path(
        f"{P}report/assign/",
        office.ReportAssignView.as_view(),
        name="soil-report-assign",
    ),
    path(
        f"{P}report/upload/",
        office.ReportUploadView.as_view(),
        name="soil-report-upload",
    ),
    path(
        f"{P}report/approve/",
        office.ReportApproveView.as_view(),
        name="soil-report-approve",
    ),
    path(
        f"{P}report/return/",
        office.ReportReturnView.as_view(),
        name="soil-report-return",
    ),
    path(
        f"{P}report/versions/<int:number>/",
        office.VersionFileView.as_view(),
        name="soil-report-version",
    ),
    path(
        f"{P}report/working-files/",
        office.WorkingFileAddView.as_view(),
        name="soil-report-working-files",
    ),
    path(
        f"{P}report/working-files/<int:file_pk>/",
        office.WorkingFileDownloadView.as_view(),
        name="soil-report-working-file",
    ),
    path(
        f"{P}final/approve/",
        office.FinalApproveView.as_view(),
        name="soil-final-approve",
    ),
    path(
        f"{P}final/reject/", office.FinalRejectView.as_view(), name="soil-final-reject"
    ),
    path(
        f"{P}final/correct/",
        office.FinalCorrectView.as_view(),
        name="soil-final-correct",
    ),
    path("final/", office.FinalQueueView.as_view(), name="soil-final-queue"),
    path("writers/", office.WriterListView.as_view(), name="soil-writers"),
]
