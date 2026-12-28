from django.urls import path

from . import views

app_name = "settlement"

urlpatterns = [
    path("compute/", views.ComputeView.as_view(), name="compute"),
    path("sets/", views.SetListView.as_view(), name="sets"),
    path("sets/<int:pk>/", views.SetDetailView.as_view(), name="set"),
    path("sets/<int:pk>/footings/", views.FootingListView.as_view(), name="footings"),
    path(
        "sets/<int:pk>/footings/<int:footing_pk>/",
        views.FootingDetailView.as_view(),
        name="footing",
    ),
    path(
        "sets/<int:pk>/footings/<int:footing_pk>/workbook/",
        views.WorkbookView.as_view(),
        name="workbook",
    ),
    path("sets/<int:pk>/files/", views.SetFileListView.as_view(), name="files"),
    path(
        "sets/<int:pk>/files/<int:file_pk>/",
        views.SetFileDetailView.as_view(),
        name="file",
    ),
]
