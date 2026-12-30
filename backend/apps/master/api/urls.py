from django.urls import path

from . import views

app_name = "master"

urlpatterns = [
    path("customers/", views.CustomerListView.as_view(), name="customers"),
    path(
        "customers/duplicates/",
        views.CustomerDuplicatesView.as_view(),
        name="customer-duplicates",
    ),
    path(
        "customers/find-by-id/",
        views.CustomerFindByIdView.as_view(),
        name="customer-find-by-id",
    ),
    path("customers/<int:pk>/", views.CustomerDetailView.as_view(), name="customer"),
    path(
        "customers/<int:pk>/archive/",
        views.CustomerArchiveView.as_view(),
        name="customer-archive",
    ),
    path(
        "customers/<int:pk>/restore/",
        views.CustomerRestoreView.as_view(),
        name="customer-restore",
    ),
    path(
        "customers/<int:pk>/id-number/",
        views.CustomerIdNumberView.as_view(),
        name="customer-id-number",
    ),
    path("offices/", views.OfficeListView.as_view(), name="offices"),
    path("offices/<int:pk>/", views.OfficeDetailView.as_view(), name="office"),
    path(
        "offices/<int:pk>/archive/",
        views.OfficeArchiveView.as_view(),
        name="office-archive",
    ),
    path(
        "offices/<int:pk>/restore/",
        views.OfficeRestoreView.as_view(),
        name="office-restore",
    ),
    path("plots/", views.PlotListView.as_view(), name="plots"),
    path("plots/<int:pk>/", views.PlotDetailView.as_view(), name="plot"),
    path(
        "plots/<int:pk>/archive/", views.PlotArchiveView.as_view(), name="plot-archive"
    ),
    path(
        "plots/<int:pk>/restore/", views.PlotRestoreView.as_view(), name="plot-restore"
    ),
    path(
        "plots/<int:pk>/approve/", views.PlotApproveView.as_view(), name="plot-approve"
    ),
    path("plots/<int:pk>/owners/", views.PlotOwnersView.as_view(), name="plot-owners"),
    path("projects/", views.ProjectListView.as_view(), name="projects"),
    path("projects/<int:pk>/", views.ProjectDetailView.as_view(), name="project"),
    path(
        "projects/<int:pk>/archive/",
        views.ProjectArchiveView.as_view(),
        name="project-archive",
    ),
    path(
        "projects/<int:pk>/restore/",
        views.ProjectRestoreView.as_view(),
        name="project-restore",
    ),
]
