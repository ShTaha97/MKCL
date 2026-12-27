from django.urls import path

from .views import PermissionListView, RoleDetailView, RoleListView, UserRolesView

app_name = "access"

urlpatterns = [
    path("permissions/", PermissionListView.as_view(), name="permissions"),
    path("roles/", RoleListView.as_view(), name="roles"),
    path("roles/<int:pk>/", RoleDetailView.as_view(), name="role"),
    path("users/<int:pk>/roles/", UserRolesView.as_view(), name="user-roles"),
]
