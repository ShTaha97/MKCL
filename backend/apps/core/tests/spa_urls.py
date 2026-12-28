"""The URL list of the cPanel profile: the app's own, then the SPA fallback."""

from config import spa, urls

urlpatterns = [*urls.urlpatterns, *spa.urlpatterns]
