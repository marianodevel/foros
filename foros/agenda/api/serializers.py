from __future__ import annotations

from rest_framework import serializers

from foros.agenda.models import Cita
from foros.agenda.models import Evento


class ActividadSerializer(serializers.ModelSerializer):
    estado_display = serializers.CharField(source="get_estado_display", read_only=True)

    def validate(self, attrs: dict) -> dict:
        inicio = attrs.get("inicio", getattr(self.instance, "inicio", None))
        fin = attrs.get("fin", getattr(self.instance, "fin", None))
        if inicio and fin and fin <= inicio:
            raise serializers.ValidationError(
                {"fin": "El fin debe ser posterior al inicio."},
            )
        return attrs


class EventoSerializer(ActividadSerializer):
    tipo_display = serializers.CharField(source="get_tipo_display", read_only=True)
    causa_numero = serializers.CharField(source="causa.numero", read_only=True)
    causa_caratula = serializers.CharField(source="causa.caratula", read_only=True)

    class Meta:
        model = Evento
        fields = [
            "id",
            "causa",
            "causa_numero",
            "causa_caratula",
            "tipo",
            "tipo_display",
            "titulo",
            "inicio",
            "fin",
            "todo_el_dia",
            "estado",
            "estado_display",
            "notas",
            "creado",
            "actualizado",
        ]
        read_only_fields = ["causa_numero", "causa_caratula", "creado", "actualizado"]


class CitaSerializer(ActividadSerializer):
    contacto_nombre = serializers.CharField(
        source="contacto.nombre",
        read_only=True,
        default="",
    )

    class Meta:
        model = Cita
        fields = [
            "id",
            "contacto",
            "contacto_nombre",
            "lugar",
            "titulo",
            "inicio",
            "fin",
            "todo_el_dia",
            "estado",
            "estado_display",
            "notas",
            "creado",
            "actualizado",
        ]
        read_only_fields = ["contacto_nombre", "creado", "actualizado"]
