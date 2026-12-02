from __future__ import annotations

from rest_framework import serializers

from foros.contactos.constants import TIPOS_INSTITUCIONALES
from foros.contactos.models import Contacto


class ContactoSerializer(serializers.ModelSerializer[Contacto]):
    tipo_display = serializers.CharField(source="get_tipo_display", read_only=True)

    class Meta:
        model = Contacto
        fields = [
            "id",
            "tipo",
            "tipo_display",
            "nombre",
            "notas",
            "activo",
            "creado",
            "actualizado",
        ]
        read_only_fields = ["creado", "actualizado"]
        # La unicidad es condicional y se valida en ``validate``.
        validators: list = []

    def validate(self, attrs: dict) -> dict:
        tipo = attrs.get("tipo", getattr(self.instance, "tipo", None))
        nombre = attrs.get("nombre", getattr(self.instance, "nombre", ""))
        if tipo in TIPOS_INSTITUCIONALES:
            duplicado = Contacto.objects.filter(tipo=tipo, nombre=nombre)
            if self.instance is not None:
                duplicado = duplicado.exclude(pk=self.instance.pk)
            if duplicado.exists():
                raise serializers.ValidationError(
                    {"nombre": "Ya existe un contacto de ese tipo con ese nombre."},
                )
        return attrs
