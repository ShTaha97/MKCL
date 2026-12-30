from django.urls import path

from . import views

P = "<int:pk>/"

urlpatterns = [
    path("", views.ReceiptListView.as_view(), name="receipts"),
    path(P, views.ReceiptDetailView.as_view(), name="receipt"),
    path(
        f"{P}confirm-summary/",
        views.ConfirmSummaryView.as_view(),
        name="receipt-confirm-summary",
    ),
    path(f"{P}assign/", views.AssignView.as_view(), name="receipt-assign"),
    path(f"{P}schedule/", views.ScheduleView.as_view(), name="receipt-schedule"),
    path(f"{P}photos/", views.PhotoView.as_view(), name="receipt-photos"),
    path(
        f"{P}photos/<str:slot>/image/",
        views.PhotoImageView.as_view(),
        name="receipt-photo-image",
    ),
    path(f"{P}visit/", views.VisitView.as_view(), name="receipt-visit"),
    path(
        f"{P}switch-base/", views.SwitchBaseView.as_view(), name="receipt-switch-base"
    ),
    path(f"{P}decide/", views.DecideView.as_view(), name="receipt-decide"),
    path(f"{P}approve/", views.ApproveView.as_view(), name="receipt-approve"),
    path(f"{P}return/", views.ReturnView.as_view(), name="receipt-return"),
    path(f"{P}payment/", views.PaymentView.as_view(), name="receipt-payment"),
    path(f"{P}recheck/", views.RecheckView.as_view(), name="receipt-recheck"),
    path(f"{P}notes/", views.NotesView.as_view(), name="receipt-notes"),
    path(f"{P}letter/", views.LetterView.as_view(), name="receipt-letter"),
    path(f"{P}external/", views.ExternalFileView.as_view(), name="receipt-external"),
    path("mine/", views.MyVisitsView.as_view(), name="receipts-mine"),
    path("board/", views.BoardView.as_view(), name="receipts-board"),
    path("board/apply/", views.BoardApplyView.as_view(), name="receipts-board-apply"),
    path(
        "technicians/", views.TechnicianListView.as_view(), name="receipts-technicians"
    ),
    path("final/", views.FinalQueueView.as_view(), name="receipts-final"),
    path("lookup/", views.LookupView.as_view(), name="receipts-lookup"),
    path("assets/<str:name>/", views.AssetView.as_view(), name="receipts-asset"),
    path("past/", views.PastListView.as_view(), name="receipts-past"),
    path("past/<int:pk>/", views.PastDetailView.as_view(), name="receipts-past-item"),
]
