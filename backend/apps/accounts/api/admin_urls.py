from django.urls import path

from .admin_views import (
    RoleOptionsView,
    UserDetailView,
    UserListView,
    UserReactivateView,
    UserSuspendView,
    UserTemporaryPasswordView,
)

app_name = "users"

urlpatterns = [
    path("", UserListView.as_view(), name="list"),
    path("role-options/", RoleOptionsView.as_view(), name="role-options"),
    path("<int:pk>/", UserDetailView.as_view(), name="detail"),
    path("<int:pk>/suspend/", UserSuspendView.as_view(), name="suspend"),
    path("<int:pk>/reactivate/", UserReactivateView.as_view(), name="reactivate"),
    path(
        "<int:pk>/temporary-password/",
        UserTemporaryPasswordView.as_view(),
        name="temporary-password",
    ),
]
