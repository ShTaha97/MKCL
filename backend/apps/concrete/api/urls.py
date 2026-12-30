from django.urls import path

from . import views

P = "<int:pk>/"
A = "<int:pk>/ages/<int:age>/"

urlpatterns = [
    path("pours/", views.PourListView.as_view(), name="concrete-pours"),
    path(f"pours/{P}", views.PourDetailView.as_view(), name="concrete-pour"),
    path(
        f"pours/{P}distribute/",
        views.DistributeView.as_view(),
        name="concrete-distribute",
    ),
    path(f"pours/{P}execute/", views.ExecuteView.as_view(), name="concrete-execute"),
    path(
        f"pours/{P}assign-receiver/",
        views.ReceiverView.as_view(),
        name="concrete-receiver",
    ),
    path(f"pours/{P}deliver/", views.DeliverView.as_view(), name="concrete-deliver"),
    path(f"pours/{P}code/", views.CodeView.as_view(), name="concrete-code"),
    path(f"pours/{P}nc/", views.NonconformityView.as_view(), name="concrete-nc"),
    path(f"pours/{P}nc-fix/", views.FixView.as_view(), name="concrete-nc-fix"),
    path(f"pours/{P}tank/", views.TankView.as_view(), name="concrete-tank"),
    path(
        f"pours/{P}photos/<int:photo>/",
        views.PhotoView.as_view(),
        name="concrete-photo",
    ),
    path(f"pours/{A}early/", views.EarlyView.as_view(), name="concrete-early"),
    path(f"pours/{A}extract/", views.ExtractView.as_view(), name="concrete-extract"),
    path(f"pours/{A}results/", views.ResultsView.as_view(), name="concrete-results"),
    path(f"pours/{A}report/", views.ReportView.as_view(), name="concrete-report"),
    path(f"pours/{A}send/", views.SendView.as_view(), name="concrete-send"),
    path(f"pours/{A}review/", views.ReviewView.as_view(), name="concrete-review"),
    path(f"pours/{A}return/", views.ReturnView.as_view(), name="concrete-return"),
    path(f"pours/{A}final/", views.FinalView.as_view(), name="concrete-final"),
    path("tank-board/", views.BoardView.as_view(), name="concrete-board"),
    path("people/", views.PeopleView.as_view(), name="concrete-people"),
]
