from django.conf import settings
from rest_framework.routers import DefaultRouter
from rest_framework.routers import SimpleRouter

from foros.agenda.api.views import CitaViewSet
from foros.agenda.api.views import EventoViewSet
from foros.contactos.api.views import ContactoViewSet
from foros.core.api.views import CausaContactoViewSet
from foros.core.api.views import CausaViewSet
from foros.core.api.views import CeldaTableroViewSet
from foros.core.api.views import CuentaExternaViewSet
from foros.core.api.views import RolContactoViewSet
from foros.core.api.views import SistemaExternoViewSet
from foros.users.api.views import UserViewSet

router = DefaultRouter() if settings.DEBUG else SimpleRouter()

router.register("users", UserViewSet)
router.register("contactos", ContactoViewSet, basename="contacto")
router.register("causas", CausaViewSet, basename="causa")
router.register("tablero-celdas", CeldaTableroViewSet, basename="tablero-celda")
router.register("causa-contactos", CausaContactoViewSet, basename="causa-contacto")
router.register("roles-contacto", RolContactoViewSet, basename="rol-contacto")
router.register("sistemas-externos", SistemaExternoViewSet, basename="sistema-externo")
router.register("cuentas-externas", CuentaExternaViewSet, basename="cuenta-externa")
router.register("eventos", EventoViewSet, basename="evento")
router.register("citas", CitaViewSet, basename="cita")


app_name = "api"
urlpatterns = router.urls
