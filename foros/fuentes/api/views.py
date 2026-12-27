from __future__ import annotations

from dataclasses import asdict

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from drf_spectacular.utils import OpenApiParameter
from drf_spectacular.utils import extend_schema
from rest_framework import generics
from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.exceptions import PermissionDenied
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from foros.fuentes import services
from foros.fuentes.adapters import EN_VIVO
from foros.fuentes.adapters.base import FuenteError
from foros.fuentes.catalogo import CATALOGO
from foros.fuentes.catalogo import Modo
from foros.fuentes.models import Cita
from foros.fuentes.models import Documento

from .permissions import PuedeAccederCita
from .permissions import SoloMiembrosAutenticados
from .serializers import BusquedaSerializer
from .serializers import CitaSerializer
from .serializers import DocumentoDetalleSerializer
from .serializers import DocumentoSerializer
from .serializers import FuenteSerializer
from .serializers import RespuestaBusquedaSerializer


class FuentesView(APIView):
    """Lista el catálogo completo de fuentes jurídicas configuradas."""

    permission_classes = [SoloMiembrosAutenticados]

    @extend_schema(responses=FuenteSerializer(many=True))
    def get(self, request):
        return Response([asdict(f) for f in CATALOGO.values()])


class BuscarView(APIView):
    """Sin ?fuente= busca solo en la base local: nada sale a terceros sin pedirlo."""

    permission_classes = [SoloMiembrosAutenticados]

    @extend_schema(
        parameters=[
            OpenApiParameter(
                "q",
                str,
                required=True,
                description="Texto a buscar (2 a 200 caracteres).",
            ),
            OpenApiParameter(
                "fuente",
                str,
                required=False,
                description="Clave de fuente. Si se omite, busca solo local.",
            ),
            OpenApiParameter(
                "limite",
                int,
                required=False,
                description="Cantidad máxima de resultados (1 a 25, default 20).",
            ),
        ],
        responses=RespuestaBusquedaSerializer,
    )
    def get(self, request):
        params = BusquedaSerializer(data=request.query_params)
        params.is_valid(raise_exception=True)
        q = params.validated_data["q"]
        limite = params.validated_data["limite"]
        clave = (params.validated_data.get("fuente") or "").strip() or None
        fuente = CATALOGO.get(clave) if clave else None
        if clave and not fuente:
            return Response(
                {"detail": "Fuente desconocida."},
                status=status.HTTP_404_NOT_FOUND,
            )
        if fuente and fuente.modo == Modo.ENLACE:
            return Response(
                {
                    "resultados": [],
                    "enlace": fuente.url,
                    "nota": fuente.nota,
                },
            )
        try:
            if clave in EN_VIVO:
                docs = services.buscar_en_vivo(clave, q, limite)
            else:
                docs = services.buscar_local(q, clave, limite)
        except FuenteError as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_502_BAD_GATEWAY,
            )
        return Response({"resultados": DocumentoSerializer(docs, many=True).data})


class DocumentoView(generics.RetrieveAPIView):
    """Detalle de un documento incluyendo el texto completo."""

    permission_classes = [SoloMiembrosAutenticados]
    queryset = Documento.objects.all()
    serializer_class = DocumentoDetalleSerializer

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()
        try:
            instance = services.completar_documento(instance)
        except FuenteError as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_502_BAD_GATEWAY,
            )
        serializer = self.get_serializer(instance)
        return Response(serializer.data)


class CitaListCreateView(generics.ListCreateAPIView):
    """Lista citas accesibles al abogado asignado o crea una nueva cita."""

    permission_classes = [SoloMiembrosAutenticados]
    serializer_class = CitaSerializer

    def get_queryset(self):
        modelo = self.request.query_params.get("modelo")
        object_id = self.request.query_params.get("object_id")
        try:
            return services.citas_accesibles_para_usuario(
                self.request.user,
                modelo=modelo,
                object_id=object_id,
            )
        except ValueError as exc:
            raise ValidationError({"detail": str(exc)}) from exc
        except LookupError as exc:
            raise NotFound(str(exc)) from exc
        except DjangoPermissionDenied as exc:
            raise PermissionDenied(str(exc)) from exc


class CitaDetailView(generics.RetrieveDestroyAPIView):
    """Consulta o elimina una cita si el usuario tiene acceso a su causa."""

    permission_classes = [SoloMiembrosAutenticados, PuedeAccederCita]
    queryset = Cita.objects.select_related("documento", "content_type")
    serializer_class = CitaSerializer
