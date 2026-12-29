from django.conf import settings
from django.urls import URLPattern, URLResolver, include, path, re_path

from apps.verify.pages import legacy_page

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
    path("api/v1/verify/", include("apps.verify.api.urls")),
    path("api/v1/settlement/", include("apps.settlement.api.urls")),
    path("api/v1/ai/", include("apps.ai.api.urls")),
    path("api/v1/lab/", include("apps.lab.api.urls")),
    path("api/v1/soil/", include("apps.soil.api.urls")),
    path("api/v1/receipts/", include("apps.receipts.api.urls")),
    path("api/v1/samples/", include("apps.samples.api.urls")),
    path("api/v1/concrete/", include("apps.concrete.api.urls")),
    path("api/v1/compaction/", include("apps.compaction.api.urls")),
    # The address printed in every QR code (D-013, D-121), on every profile.
    re_path(r"^mkcl-lab/v\.php$", legacy_page, name="verify-legacy"),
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
