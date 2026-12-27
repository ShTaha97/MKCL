from django.urls import path

from .views import NotificationListView, ReadAllView, UnreadCountView

app_name = "notifications"

urlpatterns = [
    path("", NotificationListView.as_view(), name="list"),
    path("unread-count/", UnreadCountView.as_view(), name="unread-count"),
    path("read-all/", ReadAllView.as_view(), name="read-all"),
]
