from django.urls import path

from . import views

app_name = "verify"

urlpatterns = [
    path("photos/", views.PhotoListView.as_view(), name="photos"),
    path("photos/order/", views.PhotoOrderView.as_view(), name="photos-order"),
    path("photos/<int:pk>/", views.PhotoDetailView.as_view(), name="photo"),
    path("photos/<int:pk>/image/", views.PhotoImageView.as_view(), name="photo-image"),
    path("<str:token>/", views.VerifyView.as_view(), name="verify"),
    path("<str:token>/download/", views.VerifyDownloadView.as_view(), name="download"),
]
