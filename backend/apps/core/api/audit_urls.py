from django.urls import path

from .audit_views import AuditEventListView

app_name = "audit"

urlpatterns = [
    path("events/", AuditEventListView.as_view(), name="events"),
]
