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

    class Meta:
        model = Evento
        fields = [
            "id",
            "causa",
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
        read_only_fields = ["creado", "actualizado"]


class CitaSerializer(ActividadSerializer):
    class Meta:
        model = Cita
        fields = [
            "id",
            "contacto",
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
        read_only_fields = ["creado", "actualizado"]
