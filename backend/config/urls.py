from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework_simplejwt.views import TokenRefreshView

from apps.accounts.token import AuditedTokenObtainPairView

urlpatterns = [
    path("admin/", admin.site.urls),
    # Authentication
    path("api/v1/auth/token/", AuditedTokenObtainPairView.as_view(), name="token_obtain_pair"),
    path("api/v1/auth/token/refresh/", TokenRefreshView.as_view(), name="token_refresh"),
    # Accounts
    path("api/v1/", include("apps.accounts.urls")),
    # Clients & CRM
    path("api/v1/", include("apps.clients.urls")),
    # Sales & ERP Operations
    path("api/v1/", include("apps.sales.urls")),
    # Projects & Task Management
    path("api/v1/", include("apps.projects.urls")),
    # Systems, modules and deployments
    path("api/v1/", include("apps.systems.urls")),
    # Finance & Accounting
    path("api/v1/", include("apps.finance.urls")),
    # Organization
    path("api/v1/", include("apps.organization.urls")),
    # People
    path("api/v1/people/", include("apps.hr.urls")),
    path("api/v1/me/", include("apps.hr.self_service_urls")),
    # Audit
    path("api/v1/", include("apps.audit.urls")),
    # Meetings
    path("api/v1/", include("apps.meetings.urls")),
    # API documentation
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
