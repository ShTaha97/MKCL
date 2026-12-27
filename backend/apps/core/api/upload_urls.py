from django.urls import path

from .upload_views import UploadCompleteView, UploadCreateView, UploadPartView

app_name = "uploads"

urlpatterns = [
    path("", UploadCreateView.as_view(), name="create"),
    path("<uuid:pk>/parts/<int:index>/", UploadPartView.as_view(), name="part"),
    path("<uuid:pk>/complete/", UploadCompleteView.as_view(), name="complete"),
]
