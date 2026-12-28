from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.staticfiles.urls import staticfiles_urlpatterns
from django.urls import include
from django.urls import path
from django.views import defaults as default_views
from django.views.generic import TemplateView

from foros.core.api.auth_views import SpectacularAPIViewProtegida
from foros.core.api.auth_views import SpectacularSwaggerViewProtegida
from foros.core.api.auth_views import obtain_auth_token_protegido
from foros.core.api.auth_views import salud_api_view
from foros.core.api.auth_views import sesion_api_view
from foros.views import dashboard_view
from foros.views import home_view

urlpatterns = [
    path("", home_view, name="home"),
    path(
        "about/",
        TemplateView.as_view(template_name="pages/about.html"),
        name="about",
    ),
    path("dashboard/", dashboard_view, name="dashboard"),
    path("agenda/", include("foros.agenda.urls", namespace="agenda")),
    path("", include("foros.core.urls", namespace="core")),
    path("contactos/", include("foros.contactos.urls", namespace="contactos")),
    path("siped/", include("foros.siped.urls", namespace="siped")),
    path("pjn/", include("foros.pjn.urls", namespace="pjn")),
    # Django Admin, use {% url 'admin:index' %}
    path(settings.ADMIN_URL, admin.site.urls),
    # User management
    path("users/", include("foros.users.urls", namespace="users")),
    path("estudio/", include("foros.users.urls_estudio", namespace="estudio")),
    path("sistema/", include("foros.users.urls_sistema", namespace="sistema")),
    path("accounts/", include("allauth.urls")),
    # Your stuff: custom urls includes go here
    # ...
    # Media files
    *static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT),
]
if settings.DEBUG:
    # Static file serving when using Gunicorn + Uvicorn for local web socket development
    urlpatterns += staticfiles_urlpatterns()

# API URLS
urlpatterns += [
    # API base url
    path("api/salud/", salud_api_view, name="api-salud"),
    path("api/sesion/", sesion_api_view, name="api-sesion"),
    path("api/siped/", include("foros.siped.api.urls")),
    path("api/pjn/", include("foros.pjn.api.urls")),
    path("api/", include("config.api_router")),
    # DRF auth token
    path("api/auth-token/", obtain_auth_token_protegido, name="obtain_auth_token"),
    path("api/schema/", SpectacularAPIViewProtegida.as_view(), name="api-schema"),
    path(
        "api/docs/",
        SpectacularSwaggerViewProtegida.as_view(url_name="api-schema"),
        name="api-docs",
    ),
]

if settings.DEBUG:
    # This allows the error pages to be debugged during development, just visit
    # these url in browser to see how these error pages look like.
    urlpatterns += [
        path(
            "400/",
            default_views.bad_request,
            kwargs={"exception": Exception("Bad Request!")},
        ),
        path(
            "403/",
            default_views.permission_denied,
            kwargs={"exception": Exception("Permission Denied")},
        ),
        path(
            "404/",
            default_views.page_not_found,
            kwargs={"exception": Exception("Page not Found")},
        ),
        path("500/", default_views.server_error),
    ]
    if "debug_toolbar" in settings.INSTALLED_APPS:
        import debug_toolbar

        urlpatterns = [
            path("__debug__/", include(debug_toolbar.urls)),
            *urlpatterns,
        ]
