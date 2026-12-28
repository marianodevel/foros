"""Endpoints REST para operar SIPED desde clientes nativos (Android)."""

from __future__ import annotations

from django.db.models import Count
from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from foros.core.espejo import CODIGO_SIPED
from foros.core.espejo import ORIGEN_SIPED_PRIVADO
from foros.core.espejo import obtener_sistema
from foros.core.funciones import exigir_funcion_externa
from foros.core.funciones_catalogo import Funcion
from foros.core.models import CuentaExterna
from foros.core.permisos import NoEsCliente
from foros.core.permisos import RequiereFuncionAPI
from foros.siped import session_manager
from foros.siped.cripto import ErrorCifrado
from foros.siped.cripto import cifrar_cookies
from foros.siped.cripto import descifrar_cookies
from foros.siped.models import Expediente
from foros.siped.models import Movimiento
from foros.siped.models import NovedadSIPED
from foros.siped.models import SesionSIPED
from foros.siped.tasks import sincronizar_documentos_task
from foros.siped.tasks import sincronizar_expedientes_task
from foros.siped.tasks import sincronizar_movimientos_task

TAREAS_POR_FASE = {
    "fase_1": sincronizar_expedientes_task,
    "fase_2": sincronizar_movimientos_task,
    "fase_3": sincronizar_documentos_task,
}


class SipedAPIView(APIView):
    permission_classes = [IsAuthenticated, NoEsCliente, RequiereFuncionAPI]
    funcion_requerida = Funcion.SIPED.value

    def _cuentas_usuario(self, request) -> list[str]:
        return list(
            CuentaExterna.objects.filter(
                usuario=request.user,
                sistema__codigo=CODIGO_SIPED,
                activo=True,
            )
            .order_by("pk")
            .values_list("identificador", flat=True),
        )

    def _resolver_username(self, request) -> str | None:
        cuentas = self._cuentas_usuario(request)
        if not cuentas:
            return None
        solicitado = (
            request.query_params.get("username")
            or (request.data.get("username") if hasattr(request, "data") else None)
            or ""
        ).strip()
        if solicitado and solicitado in cuentas:
            return solicitado
        return cuentas[0]

    def _construir_estado(self, request, username: str | None) -> dict:
        cuentas = self._cuentas_usuario(request)
        if not username:
            return {
                "conectado": False,
                "sesion_activa": False,
                "username": "",
                "ultimo_polling": None,
                "ultimo_error": "",
                "novedades_sin_ver": 0,
                "total_expedientes": 0,
                "cuentas": cuentas,
            }
        sesion = SesionSIPED.objects.filter(username_intranet=username).first()
        activa = bool(
            sesion is not None
            and sesion.estado == SesionSIPED.Estado.ACTIVA
            and sesion.cookies_cifradas,
        )
        return {
            "conectado": sesion is not None,
            "sesion_activa": activa,
            "username": username,
            "ultimo_polling": sesion.ultimo_polling if sesion else None,
            "ultimo_error": sesion.ultimo_error if sesion else "",
            "novedades_sin_ver": NovedadSIPED.objects.filter(
                usuario_asignado=username,
                vista=False,
            ).count(),
            "total_expedientes": Expediente.objects.filter(
                usuario_asignado=username,
                origen=ORIGEN_SIPED_PRIVADO,
            ).count(),
            "cuentas": cuentas,
        }


class SipedEstadoAPIView(SipedAPIView):
    def get(self, request):
        username = self._resolver_username(request)
        return Response(self._construir_estado(request, username))


class SipedLoginAPIView(SipedAPIView):
    def post(self, request):
        username = str(request.data.get("username") or "").strip()
        password = str(request.data.get("password") or "")
        if not username or not password:
            return Response(
                {"detail": "Ingresá tu usuario y contraseña de SIPED."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        exigir_funcion_externa(request, Funcion.SIPED.value, username)

        cookies = session_manager.autenticar_en_siped(username, password)
        if not cookies:
            return Response(
                {"detail": "Usuario o contraseña de SIPED incorrectos."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        SesionSIPED.objects.update_or_create(
            username_intranet=username,
            defaults={
                "cookies_cifradas": cifrar_cookies(cookies),
                "estado": SesionSIPED.Estado.ACTIVA,
                "ultimo_error": "",
                "fallos_consecutivos": 0,
                "proximo_intento": None,
            },
        )
        sistema = obtener_sistema(CODIGO_SIPED, nombre="SIPED")
        existente = CuentaExterna.objects.filter(
            sistema=sistema,
            identificador=username,
        ).first()
        if existente is None:
            CuentaExterna.objects.create(
                usuario=request.user,
                sistema=sistema,
                identificador=username,
                activo=True,
            )
        elif existente.usuario_id == request.user.pk and not existente.activo:
            existente.activo = True
            existente.save(update_fields=["activo"])

        return Response(self._construir_estado(request, username))


class SipedLogoutAPIView(SipedAPIView):
    def post(self, request):
        username = self._resolver_username(request)
        if username:
            SesionSIPED.objects.filter(username_intranet=username).update(
                estado=SesionSIPED.Estado.EXPIRADA,
                cookies_cifradas="",
            )
        return Response(self._construir_estado(request, username))


class SipedExpedientesAPIView(SipedAPIView):
    def get(self, request):
        username = self._resolver_username(request)
        if not username:
            return Response({"count": 0, "results": []})
        qs = (
            Expediente.objects.filter(
                usuario_asignado=username,
                origen=ORIGEN_SIPED_PRIVADO,
            )
            .annotate(total_movimientos=Count("movimientos"))
            .order_by("-fecha_ult_mov", "numero_expediente")
        )
        busqueda = request.query_params.get("q", "").strip()
        if busqueda:
            qs = qs.filter(
                Q(numero_expediente__icontains=busqueda)
                | Q(caratula__icontains=busqueda)
                | Q(dependencia__icontains=busqueda),
            )
        items = [
            {
                "id": exp.pk,
                "numero_expediente": exp.numero_expediente,
                "caratula": exp.caratula,
                "estado": exp.estado or "",
                "fecha_ult_mov": exp.fecha_ult_mov,
                "dependencia": exp.dependencia or "",
                "secretaria": exp.secretaria or "",
                "localidad": exp.localidad or "",
                "link_detalle": exp.link_detalle or "",
                "total_movimientos": exp.total_movimientos,
            }
            for exp in qs[:200]
        ]
        return Response({"count": len(items), "results": items})


class SipedMovimientosAPIView(SipedAPIView):
    def get(self, request, pk: int):
        username = self._resolver_username(request)
        if not username:
            return Response({"count": 0, "results": []})
        expediente = get_object_or_404(
            Expediente,
            pk=pk,
            usuario_asignado=username,
        )
        movs = Movimiento.objects.filter(expediente=expediente).ordenados_por_evento()
        items = [
            {
                "id": str(mov.pk),
                "codigo_escrito": mov.codigo_escrito or "",
                "tipo": mov.tipo or "",
                "estado": mov.estado or "",
                "generado_por": mov.generado_por or "",
                "descripcion": mov.descripcion or "",
                "tasa": mov.tasa or "",
                "fecha_presentacion": mov.fecha_presentacion,
                "fecha_firma": mov.fecha_firma,
                "fecha_publicacion": mov.fecha_publicacion,
                "link_escrito": mov.link_escrito or "",
            }
            for mov in movs[:200]
        ]
        return Response({"count": len(items), "results": items})


class SipedNovedadesAPIView(SipedAPIView):
    def get(self, request):
        username = self._resolver_username(request)
        if not username:
            return Response({"count": 0, "results": []})
        qs = NovedadSIPED.objects.filter(usuario_asignado=username).select_related(
            "expediente",
        )
        if request.query_params.get("todas") != "1":
            qs = qs.filter(vista=False)
        items = [
            {
                "id": nov.pk,
                "expediente_id": nov.expediente_id,
                "numero_expediente": nov.expediente.numero_expediente,
                "caratula": nov.expediente.caratula,
                "tipo": nov.tipo,
                "tipo_display": nov.get_tipo_display(),
                "cantidad_movimientos": nov.cantidad_movimientos,
                "detalle": nov.detalle,
                "detectada_en": nov.detectada_en,
                "vista": nov.vista,
            }
            for nov in qs.order_by("-detectada_en")[:50]
        ]
        return Response({"count": len(items), "results": items})


class SipedMarcarNovedadesVistasAPIView(SipedAPIView):
    def post(self, request):
        username = self._resolver_username(request)
        if not username:
            return Response({"actualizadas": 0})
        actualizadas = NovedadSIPED.objects.filter(
            usuario_asignado=username,
            vista=False,
        ).update(vista=True)
        return Response({"actualizadas": actualizadas})


class SipedSincronizarAPIView(SipedAPIView):
    def post(self, request):
        username = self._resolver_username(request)
        fase = str(request.data.get("fase") or "fase_1").strip()
        tarea = TAREAS_POR_FASE.get(fase)
        if tarea is None:
            return Response(
                {"detail": "Fase de sincronización inválida."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not username:
            return Response(
                {"detail": "Primero iniciá sesión en SIPED."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        exigir_funcion_externa(request, Funcion.SIPED.value, username)
        sesion = SesionSIPED.objects.filter(
            username_intranet=username,
            estado=SesionSIPED.Estado.ACTIVA,
            cookies_cifradas__gt="",
        ).first()
        if sesion is None:
            return Response(
                {"detail": "La sesión de SIPED expiró. Ingresá nuevamente."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            cookies = descifrar_cookies(sesion.cookies_cifradas)
        except ErrorCifrado:
            msg = "No se pudo leer la sesión cifrada. Iniciá sesión de nuevo."
            return Response(
                {"detail": msg},
                status=status.HTTP_400_BAD_REQUEST,
            )
        tarea.delay(cookies, username)
        return Response(
            {"encolada": True, "fase": fase, "username": username},
            status=status.HTTP_202_ACCEPTED,
        )
