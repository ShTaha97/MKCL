from django.urls import path

from . import views

P = "<int:pk>/"

urlpatterns = [
    path("", views.RequestListView.as_view(), name="compaction"),
    path(P, views.RequestDetailView.as_view(), name="compaction-request"),
    path(f"{P}payment/", views.PaymentView.as_view(), name="compaction-payment"),
    path(f"{P}assign/", views.AssignView.as_view(), name="compaction-assign"),
    path(f"{P}entry/", views.EntryView.as_view(), name="compaction-entry"),
    path(f"{P}points/", views.PointListView.as_view(), name="compaction-points"),
    path(
        f"{P}points/<int:point>/",
        views.PointDetailView.as_view(),
        name="compaction-point",
    ),
    path(
        f"{P}points/<int:point>/photos/",
        views.PhotoView.as_view(),
        name="compaction-photos",
    ),
    path(
        f"{P}photos/<int:photo>/",
        views.PhotoDetailView.as_view(),
        name="compaction-photo",
    ),
    path(
        f"{P}photos/<int:photo>/image/",
        views.PhotoImageView.as_view(),
        name="compaction-photo-image",
    ),
    path(f"{P}send/", views.SendView.as_view(), name="compaction-send"),
    path(f"{P}check/", views.CheckView.as_view(), name="compaction-check"),
    path(f"{P}return/", views.ReturnView.as_view(), name="compaction-return"),
    path(f"{P}approve/", views.ApproveView.as_view(), name="compaction-approve"),
    path(f"{P}report/", views.ReportView.as_view(), name="compaction-report"),
    path("mine/", views.MineView.as_view(), name="compaction-mine"),
    path("final/", views.FinalQueueView.as_view(), name="compaction-final"),
    path(
        "technicians/",
        views.TechnicianListView.as_view(),
        name="compaction-technicians",
    ),
    path("contracts/", views.ContractListView.as_view(), name="compaction-contracts"),
    path(
        f"contracts/{P}",
        views.ContractDetailView.as_view(),
        name="compaction-contract",
    ),
    path(
        f"contracts/{P}link-receipt/",
        views.LinkReceiptView.as_view(),
        name="compaction-contract-link-receipt",
    ),
]
