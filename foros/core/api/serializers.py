from __future__ import annotations

from rest_framework import serializers
from rest_framework.validators import UniqueTogetherValidator

from foros.core.models import Causa
from foros.core.models import CausaContacto
from foros.core.models import CeldaTablero
from foros.core.models import CuentaExterna
from foros.core.models import RolContacto
from foros.core.models import SistemaExterno


class SistemaExternoSerializer(serializers.ModelSerializer[SistemaExterno]):
    class Meta:
        model = SistemaExterno
        fields = ["id", "codigo", "nombre", "activo"]


class CuentaExternaSerializer(serializers.ModelSerializer[CuentaExterna]):
    class Meta:
        model = CuentaExterna
        fields = ["id", "usuario", "sistema", "identificador", "activo"]

    def validate(self, attrs: dict) -> dict:
        sistema = attrs.get("sistema", getattr(self.instance, "sistema", None))
        identificador = attrs.get(
            "identificador",
            getattr(self.instance, "identificador", ""),
        )
        duplicado = CuentaExterna.objects.filter(
            sistema=sistema,
            identificador=identificador,
        )
        if self.instance is not None:
            duplicado = duplicado.exclude(pk=self.instance.pk)
        if duplicado.exists():
            raise serializers.ValidationError(
                {"identificador": "Ese identificador ya está asociado al sistema."},
            )
        return attrs


class RolContactoSerializer(serializers.ModelSerializer[RolContacto]):
    class Meta:
        model = RolContacto
        fields = ["id", "nombre", "tipo_contacto"]


class CausaSerializer(serializers.ModelSerializer[Causa]):
    tipo_display = serializers.CharField(source="get_tipo_display", read_only=True)
    juzgado_nombre = serializers.CharField(
        source="juzgado.nombre",
        read_only=True,
        default="",
    )
    organismo_nombre = serializers.CharField(
        source="organismo.nombre",
        read_only=True,
        default="",
    )
    sistema_nombre = serializers.CharField(
        source="sistema.nombre",
        read_only=True,
        default="",
    )

    class Meta:
        model = Causa
        fields = [
            "id",
            "tipo",
            "tipo_display",
            "numero",
            "caratula",
            "estado",
            "fecha_ult_mov",
            "inactiva_tablero",
            "notas",
            "sistema",
            "sistema_nombre",
            "referencia_externa",
            "juzgado",
            "juzgado_nombre",
            "secretaria",
            "organismo",
            "organismo_nombre",
            "creado",
            "actualizado",
        ]
        read_only_fields = [
            "fecha_ult_mov",
            "inactiva_tablero",
            "creado",
            "actualizado",
        ]
        # La unicidad es condicional y se valida en ``validate``.
        validators: list = []

    def validate(self, attrs: dict) -> dict:
        sistema = attrs.get("sistema", getattr(self.instance, "sistema", None))
        referencia = attrs.get(
            "referencia_externa",
            getattr(self.instance, "referencia_externa", ""),
        )
        if sistema and referencia:
            duplicada = Causa.objects.filter(
                sistema=sistema,
                referencia_externa=referencia,
            )
            if self.instance is not None:
                duplicada = duplicada.exclude(pk=self.instance.pk)
            if duplicada.exists():
                raise serializers.ValidationError(
                    {"referencia_externa": "Esa causa ya existe para el sistema."},
                )
        return attrs


class CausaClienteSerializer(serializers.ModelSerializer[Causa]):
    tipo_display = serializers.CharField(source="get_tipo_display", read_only=True)
    juzgado_nombre = serializers.CharField(
        source="juzgado.nombre",
        read_only=True,
        default="",
    )
    organismo_nombre = serializers.CharField(
        source="organismo.nombre",
        read_only=True,
        default="",
    )
    sistema_nombre = serializers.CharField(
        source="sistema.nombre",
        read_only=True,
        default="",
    )

    class Meta:
        model = Causa
        fields = [
            "id",
            "tipo",
            "tipo_display",
            "numero",
            "caratula",
            "estado",
            "fecha_ult_mov",
            "sistema_nombre",
            "juzgado",
            "juzgado_nombre",
            "secretaria",
            "organismo",
            "organismo_nombre",
            "creado",
            "actualizado",
        ]
        read_only_fields = fields


class CausaContactoSerializer(serializers.ModelSerializer[CausaContacto]):
    class Meta:
        model = CausaContacto
        fields = ["id", "causa", "contacto", "rol", "autorizado_portal"]
        read_only_fields = ["autorizado_portal"]
        validators = [
            UniqueTogetherValidator(
                queryset=CausaContacto.objects.all(),
                fields=["causa", "contacto", "rol"],
                message="Ese contacto ya está vinculado con ese rol.",
            ),
        ]


class CeldaTableroSerializer(serializers.ModelSerializer[CeldaTablero]):
    causa_numero = serializers.CharField(source="causa.numero", read_only=True)
    causa_caratula = serializers.CharField(source="causa.caratula", read_only=True)

    class Meta:
        model = CeldaTablero
        fields = [
            "id",
            "causa",
            "causa_numero",
            "causa_caratula",
            "titulo",
            "descripcion",
            "fecha",
            "color",
            "orden",
            "evento_origen",
            "creado",
            "actualizado",
        ]
        read_only_fields = [
            "causa_numero",
            "causa_caratula",
            "evento_origen",
            "creado",
            "actualizado",
        ]


class CausaTableroSerializer(serializers.ModelSerializer[Causa]):
    juzgado_nombre = serializers.CharField(
        source="juzgado.nombre",
        read_only=True,
        default="",
    )
    pendientes_count = serializers.SerializerMethodField()
    total_celdas = serializers.SerializerMethodField()
    celdas = CeldaTableroSerializer(
        source="celdas_ordenadas",
        many=True,
        read_only=True,
    )

    class Meta:
        model = Causa
        fields = [
            "id",
            "numero",
            "caratula",
            "estado",
            "juzgado_nombre",
            "inactiva_tablero",
            "orden_tablero",
            "pendientes_count",
            "total_celdas",
            "celdas",
        ]

    def get_pendientes_count(self, obj: Causa) -> int:
        celdas = getattr(obj, "celdas_ordenadas", [])
        return sum(1 for celda in celdas if celda.color == "rojo")

    def get_total_celdas(self, obj: Causa) -> int:
        return len(getattr(obj, "celdas_ordenadas", []))


class MovimientoExternoSerializer(serializers.Serializer):
    id = serializers.CharField(read_only=True)
    codigo_escrito = serializers.CharField(read_only=True, allow_blank=True)
    tipo = serializers.CharField(read_only=True, allow_blank=True)
    estado = serializers.CharField(read_only=True, allow_blank=True)
    generado_por = serializers.CharField(read_only=True, allow_blank=True)
    descripcion = serializers.CharField(read_only=True, allow_blank=True)
    tasa = serializers.CharField(read_only=True, allow_blank=True)
    fecha_presentacion = serializers.DateTimeField(read_only=True, allow_null=True)
    fecha_firma = serializers.DateTimeField(read_only=True, allow_null=True)
    fecha_publicacion = serializers.DateTimeField(read_only=True, allow_null=True)
    link_escrito = serializers.CharField(read_only=True, allow_blank=True)
