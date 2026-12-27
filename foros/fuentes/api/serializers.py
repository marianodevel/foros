from __future__ import annotations

from drf_spectacular.utils import extend_schema_serializer
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied

from foros.fuentes import services
from foros.fuentes.models import Cita
from foros.fuentes.models import Documento
from foros.fuentes.permisos import puede_acceder_objeto


class FuenteSerializer(serializers.Serializer):
    clave = serializers.CharField(read_only=True)
    nombre = serializers.CharField(read_only=True)
    jurisdiccion = serializers.CharField(read_only=True)
    modo = serializers.CharField(read_only=True)
    url = serializers.CharField(read_only=True)
    nota = serializers.CharField(read_only=True)


class DocumentoSerializer(serializers.ModelSerializer[Documento]):
    class Meta:
        model = Documento
        fields = [
            "id",
            "fuente",
            "tipo",
            "titulo",
            "resumen",
            "organismo",
            "fecha",
            "url",
            "datos",
        ]


class DocumentoDetalleSerializer(DocumentoSerializer):
    class Meta(DocumentoSerializer.Meta):
        fields = [*DocumentoSerializer.Meta.fields, "texto"]


class BusquedaSerializer(serializers.Serializer):
    q = serializers.CharField(min_length=2, max_length=200)
    fuente = serializers.CharField(required=False, allow_blank=True)
    limite = serializers.IntegerField(min_value=1, max_value=25, default=20)


class RespuestaBusquedaSerializer(serializers.Serializer):
    resultados = DocumentoSerializer(many=True)
    enlace = serializers.CharField(required=False)
    nota = serializers.CharField(required=False)


@extend_schema_serializer(component_name="CitaJuridica")
class CitaSerializer(serializers.ModelSerializer[Cita]):
    modelo = serializers.CharField(
        write_only=True,
        help_text="app_label.modelo",
    )

    class Meta:
        model = Cita
        fields = [
            "id",
            "documento",
            "modelo",
            "object_id",
            "titulo_citado",
            "texto_citado",
            "url_citada",
            "creada",
        ]
        read_only_fields = ["titulo_citado", "texto_citado", "url_citada", "creada"]

    def validate(self, attrs: dict) -> dict:
        modelo = attrs.pop("modelo")
        try:
            ct, destino = services.resolver_objeto_citable(modelo, attrs["object_id"])
        except ValueError as exc:
            raise serializers.ValidationError({"modelo": str(exc)}) from exc
        except LookupError as exc:
            raise serializers.ValidationError({"object_id": "No existe."}) from exc

        request = self.context.get("request")
        usuario = request.user if request is not None else None
        if not puede_acceder_objeto(usuario, destino, accion="crear"):
            msg = "No tenés permiso para citar en este expediente."
            raise PermissionDenied(msg)

        doc = attrs["documento"]
        attrs.update(
            content_type=ct,
            object_id=str(destino.pk),
            titulo_citado=doc.titulo,
            texto_citado=doc.texto or doc.resumen,
            url_citada=doc.url,
        )
        return attrs

    def to_representation(self, instance: Cita) -> dict:
        data = super().to_representation(instance)
        data["modelo"] = (
            f"{instance.content_type.app_label}.{instance.content_type.model}"
        )
        return data
