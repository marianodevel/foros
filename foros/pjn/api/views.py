"""Endpoints REST para operar PJN (SCW) desde clientes nativos (Android)."""

from __future__ import annotations

from django.db.models import Count
from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from foros.core.espejo import obtener_sistema
from foros.core.funciones import exigir_funcion_externa
from foros.core.funciones_catalogo import Funcion
from foros.core.models import CuentaExterna
from foros.core.permisos import NoEsCliente
from foros.core.permisos import RequiereFuncionAPI
from foros.pjn.auth import autenticar_en_pjn
from foros.pjn.auth import normalizar_cuit
from foros.pjn.constants import CODIGO_PJN
from foros.pjn.exceptions import ErrorPJN
from foros.pjn.models import ActuacionPJN
from foros.pjn.models import ExpedientePJN
from foros.pjn.models import NovedadPJN
from foros.pjn.models import SesionPJN
from foros.pjn.services import guardar_sesion_pjn
from foros.pjn.services import marcar_sesion_expirada
from foros.pjn.tasks import descargar_pdfs_expediente_pjn_task
from foros.pjn.tasks import sincronizar_actuaciones_pjn_task
from foros.pjn.tasks import sincronizar_expedientes_pjn_task


class PjnAPIView(APIView):
    permission_classes = [IsAuthenticated, NoEsCliente, RequiereFuncionAPI]
    funcion_requerida = Funcion.PJN.value

    def _cuentas_usuario(self, request) -> list[str]:
        identificadores = CuentaExterna.objects.filter(
            usuario=request.user,
            sistema__codigo=CODIGO_PJN,
            activo=True,
        ).order_by("pk").values_list("identificador", flat=True)
        return [normalizar_cuit(item) for item in identificadores if item]

    def _resolver_cuit(self, request) -> str | None:
        cuentas = self._cuentas_usuario(request)
        if not cuentas:
            return None
        raw = (
            request.query_params.get("cuit")
            or (request.data.get("cuit") if hasattr(request, "data") else None)
            or ""
        ).strip()
        if raw:
            norm = normalizar_cuit(raw)
            if norm in cuentas:
                return norm
        return cuentas[0]

    def _construir_estado(self, request, cuit: str | None) -> dict:
        cuentas = self._cuentas_usuario(request)
        if not cuit:
            return {
                "conectado": False,
                "sesion_activa": False,
                "cuit": "",
                "nombre_usuario": "",
                "ultimo_polling": None,
                "ultimo_error": "",
                "novedades_sin_ver": 0,
                "total_expedientes": 0,
                "cuentas": cuentas,
            }
        sesion = SesionPJN.objects.filter(cuit=cuit).first()
        activa = bool(
            sesion is not None
            and sesion.estado == SesionPJN.Estado.ACTIVA
            and sesion.tokens_cifrados,
        )
        return {
            "conectado": sesion is not None,
            "sesion_activa": activa,
            "cuit": cuit,
            "nombre_usuario": sesion.nombre_usuario if sesion else "",
            "ultimo_polling": sesion.ultimo_polling if sesion else None,
            "ultimo_error": sesion.ultimo_error if sesion else "",
            "novedades_sin_ver": NovedadPJN.objects.filter(
                cuit_usuario=cuit,
                vista=False,
            ).count(),
            "total_expedientes": ExpedientePJN.objects.filter(
                cuit_usuario=cuit,
            ).count(),
            "cuentas": cuentas,
        }


class PjnEstadoAPIView(PjnAPIView):
    def get(self, request):
        cuit = self._resolver_cuit(request)
        return Response(self._construir_estado(request, cuit))


class PjnLoginAPIView(PjnAPIView):
    def post(self, request):
        cuit = str(request.data.get("cuit") or "").strip()
        password = str(request.data.get("password") or "")
        if not cuit or not password:
            return Response(
                {"detail": "Ingresá tu CUIT y contraseña del PJN."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        cuit_norm = normalizar_cuit(cuit)
        exigir_funcion_externa(request, Funcion.PJN.value, cuit_norm)

        try:
            datos_sesion = autenticar_en_pjn(cuit, password)
        except ErrorPJN as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not datos_sesion:
            return Response(
                {"detail": "CUIT o contraseña del PJN incorrectos."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        cuit_sesion = normalizar_cuit(datos_sesion["cuit"])
        guardar_sesion_pjn(cuit_sesion, datos_sesion)
        sistema = obtener_sistema(CODIGO_PJN, nombre="PJN")
        existente = CuentaExterna.objects.filter(
            sistema=sistema,
            identificador__in={cuit_sesion, cuit_norm},
        ).first()
        if existente is None:
            CuentaExterna.objects.create(
                usuario=request.user,
                sistema=sistema,
                identificador=cuit_sesion,
                activo=True,
            )
        elif existente.usuario_id == request.user.pk and not existente.activo:
            existente.activo = True
            existente.save(update_fields=["activo"])

        return Response(self._construir_estado(request, cuit_sesion))


class PjnLogoutAPIView(PjnAPIView):
    def post(self, request):
        cuit = self._resolver_cuit(request)
        if cuit:
            marcar_sesion_expirada(cuit)
        return Response(self._construir_estado(request, cuit))


class PjnExpedientesAPIView(PjnAPIView):
    def get(self, request):
        cuit = self._resolver_cuit(request)
        if not cuit:
            return Response({"count": 0, "results": []})
        qs = (
            ExpedientePJN.objects.filter(cuit_usuario=cuit)
            .annotate(total_actuaciones=Count("actuaciones"))
            .order_by("-fecha_ult_actuacion", "clave")
        )
        busqueda = request.query_params.get("q", "").strip()
        if busqueda:
            qs = qs.filter(
                Q(clave__icontains=busqueda) | Q(caratula__icontains=busqueda),
            )
        if request.query_params.get("favoritos") == "1":
            qs = qs.filter(es_favorito=True)
        items = [
            {
                "id": exp.pk,
                "pjn_id": exp.pjn_id,
                "clave": exp.clave,
                "caratula": exp.caratula,
                "situacion": exp.situacion,
                "fecha_ult_actuacion": exp.fecha_ult_actuacion,
                "camara_abreviatura": exp.camara_abreviatura,
                "camara_descripcion": exp.camara_descripcion,
                "oficina_descripcion": exp.oficina_descripcion,
                "es_favorito": exp.es_favorito,
                "fuera_de_tramite": exp.fuera_de_tramite,
                "total_actuaciones": exp.total_actuaciones,
            }
            for exp in qs[:200]
        ]
        return Response({"count": len(items), "results": items})


class PjnActuacionesAPIView(PjnAPIView):
    def get(self, request, pk: int):
        cuit = self._resolver_cuit(request)
        if not cuit:
            return Response({"count": 0, "results": []})
        expediente = get_object_or_404(
            ExpedientePJN,
            pk=pk,
            cuit_usuario=cuit,
        )
        actuaciones = ActuacionPJN.objects.filter(
            expediente=expediente,
        ).ordenadas_por_fecha()
        items = [
            {
                "id": act.pk,
                "pjn_id": act.pjn_id,
                "fecha_actuacion": act.fecha_actuacion,
                "tipo": act.tipo,
                "detalle": act.detalle,
                "oficina": act.oficina,
                "fojas_texto": act.fojas_texto,
                "tiene_documento": act.tiene_documento,
                "pdf_cacheado": act.pdf_cacheado,
            }
            for act in actuaciones[:200]
        ]
        return Response({"count": len(items), "results": items})


class PjnNovedadesAPIView(PjnAPIView):
    def get(self, request):
        cuit = self._resolver_cuit(request)
        if not cuit:
            return Response({"count": 0, "results": []})
        qs = NovedadPJN.objects.filter(cuit_usuario=cuit).select_related("expediente")
        if request.query_params.get("todas") != "1":
            qs = qs.filter(vista=False)
        items = [
            {
                "id": nov.pk,
                "expediente_id": nov.expediente_id,
                "clave": nov.expediente.clave,
                "caratula": nov.expediente.caratula,
                "tipo": nov.tipo,
                "tipo_display": nov.get_tipo_display(),
                "cantidad_actuaciones": nov.cantidad_actuaciones,
                "detalle": nov.detalle,
                "detectada_en": nov.detectada_en,
                "vista": nov.vista,
            }
            for nov in qs.order_by("-detectada_en")[:50]
        ]
        return Response({"count": len(items), "results": items})


class PjnMarcarNovedadesVistasAPIView(PjnAPIView):
    def post(self, request):
        cuit = self._resolver_cuit(request)
        if not cuit:
            return Response({"actualizadas": 0})
        actualizadas = NovedadPJN.objects.filter(
            cuit_usuario=cuit,
            vista=False,
        ).update(vista=True)
        return Response({"actualizadas": actualizadas})


class PjnSincronizarAPIView(PjnAPIView):
    def post(self, request):
        cuit = self._resolver_cuit(request)
        if not cuit:
            return Response(
                {"detail": "Primero iniciá sesión en PJN."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        exigir_funcion_externa(request, Funcion.PJN.value, cuit)
        sesion = SesionPJN.objects.filter(
            cuit=cuit,
            estado=SesionPJN.Estado.ACTIVA,
            tokens_cifrados__gt="",
        ).first()
        if sesion is None:
            return Response(
                {"detail": "La sesión del PJN expiró. Ingresá nuevamente."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        tipo = str(request.data.get("tipo") or "expedientes").strip()
        expediente_id = request.data.get("expediente_id")
        if tipo == "expedientes":
            sincronizar_expedientes_pjn_task.delay(
                cuit,
                incluir_fuera_de_tramite=bool(
                    request.data.get("incluir_fuera_de_tramite", False),
                ),
                incluir_favoritos=bool(request.data.get("incluir_favoritos", True)),
            )
        elif tipo == "actuaciones":
            sincronizar_actuaciones_pjn_task.delay(cuit)
        elif tipo in {"expediente", "pdfs"}:
            if not expediente_id:
                return Response(
                    {"detail": "Falta indicar el expediente."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            expediente = get_object_or_404(
                ExpedientePJN,
                pk=int(expediente_id),
                cuit_usuario=cuit,
            )
            if tipo == "expediente":
                sincronizar_actuaciones_pjn_task.delay(
                    cuit,
                    expediente_pk=expediente.pk,
                )
            else:
                descargar_pdfs_expediente_pjn_task.delay(cuit, expediente.pk)
        else:
            return Response(
                {"detail": "Tipo de sincronización inválido."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(
            {"encolada": True, "tipo": tipo, "cuit": cuit},
            status=status.HTTP_202_ACCEPTED,
        )
