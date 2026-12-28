from django.conf import settings
from django.urls import URLPattern, URLResolver, include, path

urlpatterns: list[URLPattern | URLResolver] = [
    path("api/v1/", include("apps.core.urls")),
    path("api/v1/auth/", include("apps.accounts.api.urls")),
    path("api/v1/users/", include("apps.accounts.api.admin_urls")),
    path("api/v1/access/", include("apps.access.api.urls")),
    path("api/v1/audit/", include("apps.core.api.audit_urls")),
    path("api/v1/uploads/", include("apps.core.api.upload_urls")),
    path("api/v1/notifications/", include("apps.notifications.api.urls")),
    path("api/v1/master/", include("apps.master.api.urls")),
    path("api/v1/barcode/", include("apps.barcode.api.urls")),
]

if settings.MKCL_SERVE_SPA:
    from config.spa import urlpatterns as spa_urlpatterns

    urlpatterns += spa_urlpatterns

if settings.DEBUG:
    from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

    urlpatterns += [
        path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
        path(
            "api/docs/",
            SpectacularSwaggerView.as_view(url_name="schema"),
            name="docs",
        ),
    ]
