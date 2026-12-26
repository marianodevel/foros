"""Modelos de base de datos para la integración con PJN (SCW v3.3.0)."""

from __future__ import annotations

from django.db import models
from django.db.models import F
from django.utils import timezone

from .constants import PERFIL_DEFECTO
from .constants import scw_base_url


class SesionPJN(models.Model):
    """Sesión SSO/OIDC del PJN persistida para sincronización y polling.

    Los tokens y cookies se guardan cifrados y nunca se almacena la contraseña.
    Es independiente del usuario de Django, igual que ``SesionSIPED``.
    """

    class Estado(models.TextChoices):
        ACTIVA = "ACTIVA", "Activa"
        EXPIRADA = "EXPIRADA", "Expirada"

    cuit = models.CharField(max_length=20, unique=True, db_index=True)
    nombre_usuario = models.CharField(max_length=255, blank=True, default="")
    tokens_cifrados = models.TextField(blank=True, default="")
    perfil_activo = models.CharField(
        max_length=50,
        blank=True,
        default=PERFIL_DEFECTO,
    )
    incluir_fuera_de_tramite = models.BooleanField(default=False)
    estado = models.CharField(
        max_length=10,
        choices=Estado.choices,
        default=Estado.ACTIVA,
        db_index=True,
    )
    actualizado_en = models.DateTimeField(auto_now=True)
    ultimo_polling = models.DateTimeField(null=True, blank=True)
    ultimo_error = models.TextField(blank=True, default="")
    fallos_consecutivos = models.PositiveIntegerField(default=0)
    proximo_intento = models.DateTimeField(null=True, blank=True)
    bloqueado_hasta = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "sesiones_pjn"
        verbose_name = "sesión de PJN"
        verbose_name_plural = "sesiones de PJN"

    def __str__(self) -> str:
        return f"{self.cuit} ({self.get_estado_display()})"


class ExpedientePJN(models.Model):
    """Expediente sincronizado desde la API autenticada de SCW."""

    cuit_usuario = models.CharField(max_length=20, db_index=True)
    pjn_id = models.BigIntegerField(db_index=True)
    clave = models.CharField(max_length=80, db_index=True)
    numero = models.IntegerField(null=True, blank=True)
    anio = models.IntegerField(null=True, blank=True)
    numero_subexpediente = models.IntegerField(default=0)
    caratula = models.CharField(max_length=500)
    situacion = models.CharField(max_length=120, blank=True, default="")
    fecha_ult_actuacion = models.DateTimeField(null=True, blank=True, db_index=True)
    camara_codigo = models.CharField(max_length=20, blank=True, default="")
    camara_abreviatura = models.CharField(max_length=20, blank=True, default="")
    camara_descripcion = models.CharField(max_length=255, blank=True, default="")
    oficina_codigo = models.CharField(max_length=50, blank=True, default="")
    oficina_descripcion = models.CharField(max_length=255, blank=True, default="")
    es_relacionado = models.BooleanField(default=True)
    es_favorito = models.BooleanField(default=False)
    fuera_de_tramite = models.BooleanField(default=False)
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "pjn_expedientes"
        verbose_name = "expediente de PJN"
        verbose_name_plural = "expedientes de PJN"
        constraints = [
            models.UniqueConstraint(
                fields=["cuit_usuario", "pjn_id"],
                name="pjn_expediente_unico_por_usuario",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.clave} ({self.cuit_usuario})"

    @property
    def link_detalle(self) -> str:
        return f"{scw_base_url()}/expediente/{self.pjn_id}"

    def juzgado_y_secretaria(self) -> tuple[str | None, str | None]:
        texto = (self.oficina_descripcion or "").strip()
        if not texto:
            return None, None
        if " - " in texto:
            izquierda, derecha = texto.rsplit(" - ", 1)
            if "secretar" in derecha.lower():
                return izquierda.strip() or None, derecha.strip() or None
        return texto, None


class NovedadPJN(models.Model):
    """Cambio detectado por el polling automático de expedientes del PJN."""

    class Tipo(models.TextChoices):
        EXPEDIENTE_NUEVO = "EXPEDIENTE_NUEVO", "Expediente nuevo"
        ACTUACIONES_NUEVAS = "ACTUACIONES_NUEVAS", "Actuaciones nuevas"

    cuit_usuario = models.CharField(max_length=20, db_index=True)
    expediente = models.ForeignKey(
        ExpedientePJN,
        on_delete=models.CASCADE,
        related_name="novedades",
    )
    tipo = models.CharField(max_length=25, choices=Tipo.choices)
    cantidad_actuaciones = models.PositiveIntegerField(default=0)
    detalle = models.CharField(max_length=255, blank=True, default="")
    detectada_en = models.DateTimeField(auto_now_add=True)
    procesada = models.BooleanField(default=False, db_index=True)
    vista = models.BooleanField(default=False, db_index=True)

    class Meta:
        db_table = "pjn_novedades"
        ordering = ["-detectada_en"]
        verbose_name = "novedad de PJN"
        verbose_name_plural = "novedades de PJN"

    def __str__(self) -> str:
        return f"{self.expediente.clave} - {self.get_tipo_display()}"


class ActuacionPJNQuerySet(models.QuerySet):
    """Consultas reutilizables para actuaciones del PJN."""

    def ordenadas_por_fecha(self):
        return self.order_by(
            F("fecha_actuacion").desc(nulls_last=True),
            "-pjn_id",
        )

    def ordenadas_cronologicamente(self):
        return self.order_by(
            F("fecha_actuacion").asc(nulls_last=True),
            "pjn_id",
        )


class ActuacionPJN(models.Model):
    """Actuación o movimiento dentro de un expediente del PJN."""

    expediente = models.ForeignKey(
        ExpedientePJN,
        on_delete=models.CASCADE,
        related_name="actuaciones",
    )
    novedad = models.ForeignKey(
        NovedadPJN,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="actuaciones",
    )
    pjn_id = models.BigIntegerField(db_index=True)
    fecha_actuacion = models.DateTimeField(null=True, blank=True, db_index=True)
    tipo = models.CharField(max_length=150, blank=True, default="")
    detalle = models.TextField(blank=True, default="")
    oficina = models.CharField(max_length=255, blank=True, default="")
    codigo_oficina = models.CharField(max_length=50, blank=True, default="")
    foja_inicial = models.IntegerField(null=True, blank=True)
    cantidad_fojas = models.IntegerField(null=True, blank=True)
    tiene_documento = models.BooleanField(default=False)
    es_actual = models.BooleanField(default=True)
    usuario_pjn = models.CharField(max_length=50, blank=True, default="")
    archivo_pdf = models.FileField(upload_to="pjn/documentos/", blank=True)
    nombre_pdf = models.CharField(max_length=255, blank=True, default="")
    pdf_descargado_en = models.DateTimeField(null=True, blank=True)

    objects = ActuacionPJNQuerySet.as_manager()

    class Meta:
        db_table = "pjn_actuaciones"
        verbose_name = "actuación de PJN"
        verbose_name_plural = "actuaciones de PJN"
        constraints = [
            models.UniqueConstraint(
                fields=["expediente", "pjn_id"],
                name="pjn_actuacion_unica_por_expediente",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.tipo or 'Actuación'} ({self.pjn_id}) - {self.expediente.clave}"

    @property
    def fojas_texto(self) -> str:
        if self.foja_inicial is None:
            return ""
        if self.cantidad_fojas and self.cantidad_fojas > 1:
            return f"{self.foja_inicial}/{self.foja_inicial + self.cantidad_fojas - 1}"
        return str(self.foja_inicial)

    @property
    def pdf_cacheado(self) -> bool:
        return bool(
            self.archivo_pdf
            and self.archivo_pdf.name
            and self.archivo_pdf.storage.exists(self.archivo_pdf.name),
        )


class DocumentoConsolidadoPJN(models.Model):
    """PDF consolidado generado a partir de las actuaciones cacheadas del PJN."""

    expediente = models.OneToOneField(
        ExpedientePJN,
        on_delete=models.CASCADE,
        related_name="documento_consolidado",
    )
    archivo = models.FileField(upload_to="pjn/consolidados/")
    nombre_original = models.CharField(max_length=255)
    cantidad_documentos = models.PositiveIntegerField(default=0)
    total_documentos_expediente = models.PositiveIntegerField(default=0)
    es_parcial = models.BooleanField(default=False)
    fecha_creacion = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        db_table = "pjn_documentos_consolidados"
        ordering = ["-fecha_creacion"]
        verbose_name = "documento consolidado de PJN"
        verbose_name_plural = "documentos consolidados de PJN"

    def __str__(self) -> str:
        return f"{self.nombre_original} ({self.expediente.clave})"

    @property
    def archivo_disponible(self) -> bool:
        return bool(
            self.archivo
            and self.archivo.name
            and self.archivo.storage.exists(self.archivo.name),
        )
