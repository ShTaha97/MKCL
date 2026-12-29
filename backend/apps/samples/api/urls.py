from django.urls import path

from . import views

P = "<int:pk>/"
T = "<int:tid>/"

urlpatterns = [
    path("", views.SampleListView.as_view(), name="samples"),
    path("catalogue/", views.CatalogueView.as_view(), name="samples-catalogue"),
    path("testers/", views.TesterListView.as_view(), name="samples-testers"),
    path(P, views.SampleDetailView.as_view(), name="sample"),
    path(f"{P}receive/", views.ReceiveView.as_view(), name="sample-receive"),
    path(
        f"{P}photos/<int:photo>/image/",
        views.PhotoImageView.as_view(),
        name="sample-photo-image",
    ),
    path(f"{P}tests/{T}assign/", views.AssignView.as_view(), name="sample-assign"),
    path(f"{P}tests/{T}result/", views.ResultView.as_view(), name="sample-result"),
    path(f"{P}extra/", views.ExtraView.as_view(), name="sample-extra"),
    path(
        f"{P}extra/<int:eid>/decide/",
        views.DecideView.as_view(),
        name="sample-extra-decide",
    ),
    path(f"{P}issue/", views.IssueView.as_view(), name="sample-issue"),
]
