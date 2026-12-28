from django.urls import path

from . import views

urlpatterns = [
    path("today/", views.TodayView.as_view(), name="lab-today"),
    path("tasks/", views.TaskListView.as_view(), name="lab-tasks"),
    path("tasks/<int:pk>/done/", views.TaskDoneView.as_view(), name="lab-task-done"),
    path("assignees/", views.AssigneesView.as_view(), name="lab-assignees"),
    path("alerts/", views.AlertListView.as_view(), name="lab-alerts"),
    path(
        "alerts/<int:pk>/resolve/",
        views.AlertResolveView.as_view(),
        name="lab-alert-resolve",
    ),
    path("inbox/", views.InboxListView.as_view(), name="lab-inbox"),
    path("inbox/<int:pk>/", views.InboxDetailView.as_view(), name="lab-inbox-item"),
    path(
        "inbox/<int:pk>/extract/",
        views.InboxExtractView.as_view(),
        name="lab-inbox-extract",
    ),
    path(
        "inbox/<int:pk>/customer/",
        views.InboxCustomerView.as_view(),
        name="lab-inbox-customer",
    ),
    path(
        "inbox/<int:pk>/handled/",
        views.InboxHandledView.as_view(),
        name="lab-inbox-handled",
    ),
    path(
        "inbox/<int:pk>/dismiss/",
        views.InboxDismissView.as_view(),
        name="lab-inbox-dismiss",
    ),
    path(
        "inbox/<int:pk>/reopen/",
        views.InboxReopenView.as_view(),
        name="lab-inbox-reopen",
    ),
    path("settings/", views.SettingsView.as_view(), name="lab-settings"),
    path("templates/", views.TemplateListView.as_view(), name="lab-templates"),
    path(
        "templates/<int:pk>/",
        views.TemplateDetailView.as_view(),
        name="lab-template",
    ),
    path(
        "templates/<int:pk>/download/",
        views.TemplateDownloadView.as_view(),
        name="lab-template-download",
    ),
    path("trial/", views.TrialView.as_view(), name="lab-trial"),
]
