"""Adaptador de PJN al contrato neutral de sistemas externos de ``core``."""

from __future__ import annotations

from typing import TYPE_CHECKING

from django.contrib.auth import get_user_model
from django.db.models.signals import post_save
from django.urls import reverse
from django.utils import timezone

from foros.core.espejo import espejar_causa_externa
from foros.core.espejo import obtener_sistema
from foros.core.models import CuentaExterna
from foros.core.sistemas import AdjuntoExterno
from foros.core.sistemas import DatosCausaExterna
from foros.core.sistemas import DetalleExterno
from foros.core.sistemas import EstadoSistemaDashboard
from foros.core.sistemas import ItemMenuSistema
from foros.core.sistemas import MovimientoExterno

from .constants import CODIGO_PJN
from .constants import NOMBRE_PJN
from .models import ActuacionPJN
from .models import DocumentoConsolidadoPJN
from .models import ExpedientePJN
from .models import NovedadPJN
from .models import SesionPJN

if TYPE_CHECKING:
    from django.http import HttpRequest

    from foros.core.models import Causa
    from foros.core.models import SistemaExterno
    from foros.users.models import Estudio


def espejar_expediente_pjn(
    expediente: ExpedientePJN,
    *,
    sistema: SistemaExterno | None = None,
    usuarios_ids: list[int] | None = None,
    estudio: Estudio | None = None,
) -> Causa:
    """Espeja un ``ExpedientePJN`` en una ``core.Causa`` vía el contrato común."""
    sistema = sistema or obtener_sistema(CODIGO_PJN, nombre=NOMBRE_PJN)
    juzgado_nombre, secretaria_nombre = expediente.juzgado_y_secretaria()
    fecha_ult_mov = (
        timezone.localdate(expediente.fecha_ult_actuacion)
        if expediente.fecha_ult_actuacion
        else None
    )
    identificadores = (expediente.cuit_usuario,) if expediente.cuit_usuario else ()
    datos = DatosCausaExterna(
        referencia_externa=str(expediente.pjn_id),
        numero=expediente.clave,
        caratula=expediente.caratula,
        estado=expediente.situacion,
        fecha_ult_mov=fecha_ult_mov,
        juzgado_nombre=juzgado_nombre,
        secretaria_nombre=secretaria_nombre,
        identificadores_cuenta=identificadores,
    )
    return espejar_causa_externa(
        sistema,
        datos,
        usuarios_ids=usuarios_ids,
        estudio=estudio,
    )


def _expediente_para_causa(causa: Causa) -> ExpedientePJN | None:
    if not causa.referencia_externa.isdigit():
        return None
    pjn_id = int(causa.referencia_externa)
    qs = ExpedientePJN.objects.filter(pjn_id=pjn_id).order_by("-actualizado_en", "-pk")
    if causa.estudio_id:
        cuits_estudio = list(
            CuentaExterna.objects.filter(
                sistema__codigo=CODIGO_PJN,
                usuario__estudio_id=causa.estudio_id,
                activo=True,
            ).values_list("identificador", flat=True),
        )
        if cuits_estudio:
            preferido = qs.filter(cuit_usuario__in=cuits_estudio).first()
            if preferido is not None:
                return preferido
    return qs.first()


class ProveedorPJN:
    """Implementación de ``ProveedorSistemaExterno`` para SCW (PJN)."""

    codigo = CODIGO_PJN
    nombre = NOMBRE_PJN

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
        expedientes = ExpedientePJN.objects.filter(
            cuit_usuario=cuenta.identificador,
        )
        total = 0
        for expediente in expedientes.iterator():
            espejar_expediente_pjn(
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
        expediente = _expediente_para_causa(causa)
        if expediente is None:
            return None, []

        doc_consolidado = DocumentoConsolidadoPJN.objects.filter(
            expediente=expediente,
        ).first()
        url_pdf_consolidado = (
            reverse("pjn:descargar_consolidado", args=[doc_consolidado.pk])
            if doc_consolidado and doc_consolidado.archivo_disponible
            else ""
        )
        detalle = DetalleExterno(
            sistema_codigo=self.codigo,
            sistema_nombre=self.nombre,
            numero=expediente.clave,
            link_detalle=expediente.link_detalle,
            url_pdf_consolidado=url_pdf_consolidado,
        )
        actuaciones_qs = ActuacionPJN.objects.filter(
            expediente=expediente,
        ).ordenadas_por_fecha()
        movimientos = [
            MovimientoExterno(
                id=act.pjn_id,
                descripcion=act.detalle,
                tipo=act.tipo,
                estado=f"Fs. {act.fojas_texto}" if act.fojas_texto else "",
                generado_por=act.oficina,
                fecha_publicacion=act.fecha_actuacion,
                adjuntos=(
                    (
                        AdjuntoExterno(
                            nombre=act.nombre_pdf or f"Actuación {act.pjn_id}.pdf",
                            url_descarga=reverse(
                                "pjn:descargar_pdf_actuacion",
                                args=[act.pk],
                            ),
                        ),
                    )
                    if act.tiene_documento
                    else ()
                ),
            )
            for act in actuaciones_qs
        ]
        return detalle, movimientos

    def estado_dashboard(
        self,
        request: HttpRequest,
    ) -> EstadoSistemaDashboard | None:
        cuit = request.session.get("pjn_cuit")
        sesion_activa = False
        novedades_sin_ver = 0
        if cuit:
            sesion = SesionPJN.objects.filter(cuit=cuit).first()
            sesion_activa = (
                True if sesion is None else sesion.estado == SesionPJN.Estado.ACTIVA
            )
            novedades_sin_ver = (
                NovedadPJN.objects.filter(
                    cuit_usuario=cuit,
                    vista=False,
                )
                .values("expediente_id")
                .distinct()
                .count()
            )
        url_login = reverse("pjn:login")
        return EstadoSistemaDashboard(
            codigo=self.codigo,
            nombre=self.nombre,
            conectado=bool(cuit),
            sesion_activa=sesion_activa,
            url_indice=reverse("pjn:indice"),
            url_login=url_login,
            url_renovar=f"{url_login}?renovar=1",
            novedades_sin_ver=novedades_sin_ver,
        )

    def item_menu(self) -> ItemMenuSistema | None:
        return ItemMenuSistema(
            codigo=self.codigo,
            nombre=self.nombre,
            namespace="pjn",
            url_name="pjn:indice",
        )


def _espejar_expediente_al_guardar(
    sender,
    instance,
    *,
    raw: bool = False,
    **kwargs,
) -> None:
    if raw:
        return
    espejar_expediente_pjn(instance)


def conectar_senales_pjn() -> None:
    """Conecta el ``post_save`` de ``ExpedientePJN`` al espejo en ``core``."""
    post_save.connect(
        _espejar_expediente_al_guardar,
        sender=ExpedientePJN,
        dispatch_uid="pjn.espejar_expediente",
    )
