from django.urls import path

from .views import AiKeyView, AiSettingsView, AiStatusView, AiTestView

urlpatterns = [
    path("status/", AiStatusView.as_view(), name="ai-status"),
    path("settings/", AiSettingsView.as_view(), name="ai-settings"),
    path("settings/key/", AiKeyView.as_view(), name="ai-key"),
    path("settings/test/", AiTestView.as_view(), name="ai-test"),
]
