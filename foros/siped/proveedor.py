"""Adaptador de SIPED al contrato neutral de sistemas externos de ``core``."""

from __future__ import annotations

from typing import TYPE_CHECKING

from django.contrib.auth import get_user_model
from django.db.models.signals import post_save
from django.urls import reverse

from foros.core.espejo import CODIGO_SIPED
from foros.core.espejo import ORIGEN_SIPED_PRIVADO
from foros.core.espejo import espejar_causa_externa
from foros.core.espejo import obtener_sistema
from foros.core.sistemas import AdjuntoExterno
from foros.core.sistemas import DatosCausaExterna
from foros.core.sistemas import DetalleExterno
from foros.core.sistemas import EstadoSistemaDashboard
from foros.core.sistemas import ItemMenuSistema
from foros.core.sistemas import MovimientoExterno

from .models import Expediente
from .models import Movimiento
from .models import NovedadSIPED
from .models import SesionSIPED

if TYPE_CHECKING:
    from django.http import HttpRequest

    from foros.core.models import Causa
    from foros.core.models import CuentaExterna
    from foros.core.models import SistemaExterno
    from foros.users.models import Estudio

NOMBRE_SIPED = "SIPED"


def espejar_expediente_siped(
    expediente: Expediente,
    *,
    sistema: SistemaExterno | None = None,
    usuarios_ids: list[int] | None = None,
    estudio: Estudio | None = None,
) -> Causa | None:
    """Espeja un ``siped.Expediente`` privado en ``core.Causa``."""
    if expediente.origen != ORIGEN_SIPED_PRIVADO:
        return None
    sistema = sistema or obtener_sistema(CODIGO_SIPED, nombre=NOMBRE_SIPED)
    identificadores = (
        (expediente.usuario_asignado,) if expediente.usuario_asignado else ()
    )
    datos = DatosCausaExterna(
        referencia_externa=str(expediente.pk),
        numero=expediente.numero_expediente,
        caratula=expediente.caratula,
        estado=expediente.estado or "",
        fecha_ult_mov=expediente.fecha_ult_mov,
        juzgado_nombre=expediente.dependencia,
        secretaria_nombre=expediente.secretaria,
        identificadores_cuenta=identificadores,
    )
    return espejar_causa_externa(
        sistema,
        datos,
        usuarios_ids=usuarios_ids,
        estudio=estudio,
    )


class ProveedorSIPED:
    """Implementación de ``ProveedorSistemaExterno`` para la intranet SIPED."""

    codigo = CODIGO_SIPED
    nombre = NOMBRE_SIPED

    def re_espejar_cuenta(self, cuenta: CuentaExterna) -> int:
        sistema = cuenta.sistema
        estudio = cuenta.usuario.estudio
        usuarios_ids = list(
            get_user_model()
            .objects.filter(
                estudio=estudio,
                cuentas_externas__sistema=sistema,
                cuentas_externas__identificador=cuenta.identificador,
                cuentas_externas__activo=True,
            )
            .values_list("pk", flat=True),
        )
        expedientes = Expediente.objects.filter(
            usuario_asignado=cuenta.identificador,
            origen=ORIGEN_SIPED_PRIVADO,
        )
        total = 0
        for expediente in expedientes.iterator():
            espejar_expediente_siped(
                expediente,
                sistema=sistema,
                usuarios_ids=usuarios_ids,
                estudio=estudio,
            )
            total += 1
        return total

    def obtener_detalle_y_movimientos(
        self,
        causa: Causa,
    ) -> tuple[DetalleExterno | None, list[MovimientoExterno]]:
        if not causa.referencia_externa.isdigit():
            return None, []
        expediente = Expediente.objects.filter(
            pk=int(causa.referencia_externa),
        ).first()
        if expediente is None:
            return None, []

        detalle = DetalleExterno(
            sistema_codigo=self.codigo,
            sistema_nombre=self.nombre,
            numero=expediente.numero_expediente,
            link_detalle=expediente.link_detalle or "",
        )
        movimientos_qs = (
            Movimiento.objects.filter(expediente=expediente)
            .ordenados_por_evento()
            .prefetch_related("documentos")
        )
        movimientos = [
            MovimientoExterno(
                id=mov.pk,
                descripcion=mov.descripcion or "",
                tipo=mov.tipo or "",
                estado=mov.estado or "",
                generado_por=mov.generado_por or "",
                codigo_escrito=mov.codigo_escrito or "",
                tasa=mov.tasa or "",
                fecha_presentacion=mov.fecha_presentacion,
                fecha_firma=mov.fecha_firma,
                fecha_publicacion=mov.fecha_publicacion,
                link_escrito=mov.link_escrito or "",
                adjuntos=tuple(
                    AdjuntoExterno(
                        nombre=doc.nombre_original,
                        url_descarga=reverse(
                            "siped:descargar_archivo",
                            args=["documentos", doc.nombre_original],
                        ),
                    )
                    for doc in mov.documentos.all()
                    if not doc.es_consolidado
                ),
            )
            for mov in movimientos_qs
        ]
        return detalle, movimientos

    def estado_dashboard(
        self,
        request: HttpRequest,
    ) -> EstadoSistemaDashboard | None:
        usuario_siped = request.session.get("siped_username")
        sesion_activa = False
        novedades_sin_ver = 0
        if usuario_siped:
            sesion = SesionSIPED.objects.filter(
                username_intranet=usuario_siped,
            ).first()
            sesion_activa = (
                True if sesion is None else sesion.estado == SesionSIPED.Estado.ACTIVA
            )
            novedades_sin_ver = (
                NovedadSIPED.objects.filter(
                    usuario_asignado=usuario_siped,
                    procesada=True,
                    vista=False,
                )
                .exclude(cantidad_movimientos=0)
                .values("expediente_id")
                .distinct()
                .count()
            )
        url_login = reverse("siped:login")
        return EstadoSistemaDashboard(
            codigo=self.codigo,
            nombre=self.nombre,
            conectado=bool(usuario_siped),
            sesion_activa=sesion_activa,
            url_indice=reverse("siped:indice"),
            url_login=url_login,
            url_renovar=f"{url_login}?renovar=1",
            novedades_sin_ver=novedades_sin_ver,
        )

    def item_menu(self) -> ItemMenuSistema | None:
        return ItemMenuSistema(
            codigo=self.codigo,
            nombre=self.nombre,
            namespace="siped",
            url_name="siped:indice",
        )


def _espejar_expediente_al_guardar(
    sender,
    instance,
    *,
    raw: bool = False,
    **kwargs,
) -> None:
    if raw or instance.origen != ORIGEN_SIPED_PRIVADO:
        return
    espejar_expediente_siped(instance)


def conectar_senales_siped() -> None:
    """Conecta el ``post_save`` de ``siped.Expediente`` al espejo en ``core``."""
    post_save.connect(
        _espejar_expediente_al_guardar,
        sender=Expediente,
        dispatch_uid="siped.espejar_expediente",
    )
