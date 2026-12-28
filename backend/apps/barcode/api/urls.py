from django.urls import path

from . import views

app_name = "barcode"

urlpatterns = [
    path("types/", views.TypeListView.as_view(), name="types"),
    path("types/<int:pk>/", views.TypeDetailView.as_view(), name="type"),
    path("reports/", views.ReportListView.as_view(), name="reports"),
    path("reports/export/", views.ReportExportView.as_view(), name="reports-export"),
    path(
        "reports/next-number/",
        views.NextNumberView.as_view(),
        name="reports-next-number",
    ),
    path("reports/<int:pk>/", views.ReportDetailView.as_view(), name="report"),
    path("reports/<int:pk>/people/", views.PeopleView.as_view(), name="report-people"),
    path("reports/<int:pk>/upload/", views.UploadView.as_view(), name="report-upload"),
    path(
        "reports/<int:pk>/reupload/",
        views.ReuploadView.as_view(),
        name="report-reupload",
    ),
    path("reports/<int:pk>/send/", views.SendView.as_view(), name="report-send"),
    path("reports/<int:pk>/reject/", views.RejectView.as_view(), name="report-reject"),
    path(
        "reports/<int:pk>/final-approve/",
        views.FinalApproveView.as_view(),
        name="report-final-approve",
    ),
    path(
        "reports/<int:pk>/restamp/",
        views.RestampView.as_view(),
        name="report-restamp",
    ),
    path(
        "reports/<int:pk>/versions/",
        views.VersionListView.as_view(),
        name="report-versions",
    ),
    path(
        "reports/<int:pk>/versions/<int:number>/",
        views.VersionDetailView.as_view(),
        name="report-version",
    ),
    path(
        "reports/<int:pk>/history/",
        views.HistoryView.as_view(),
        name="report-history",
    ),
    path("reports/<int:pk>/notes/", views.NoteView.as_view(), name="report-notes"),
    path(
        "reports/<int:pk>/download/",
        views.DownloadView.as_view(),
        name="report-download",
    ),
    path("dashboard/", views.DashboardView.as_view(), name="dashboard"),
    path("members/", views.MemberListView.as_view(), name="members"),
    path("jobs/", views.BulkJobListView.as_view(), name="jobs"),
    path("jobs/<int:pk>/", views.BulkJobDetailView.as_view(), name="job"),
]
