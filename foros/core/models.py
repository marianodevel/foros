"""Modelos neutrales: sistemas externos, cuentas y causas.

La app no es dueña de la autenticación de SIPED ni de la de ningún otro
sistema. Cada usuario de Django declara sus identificadores en esos sistemas
(``CuentaExterna``) y las causas se guardan como una entidad neutral que
puede o no estar respaldada por un sistema externo.
"""

from __future__ import annotations

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from foros.contactos.constants import TipoContacto

from .constants import ColorTablero
from .constants import TipoCausa
from .funciones_catalogo import Funcion


class RegistroAuditado(models.Model):
    """Base abstracta con autoría y fechas de creación y modificación."""

    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        verbose_name=_("creado por"),
    )
    actualizado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        verbose_name=_("actualizado por"),
    )
    creado = models.DateTimeField(_("creado"), auto_now_add=True)
    actualizado = models.DateTimeField(_("actualizado"), auto_now=True)

    class Meta:
        abstract = True


class SistemaExterno(models.Model):
    """Sistema del que provienen causas, usuarios o datos."""

    codigo = models.SlugField(_("código"), max_length=50, unique=True)
    nombre = models.CharField(_("nombre"), max_length=100)
    activo = models.BooleanField(_("activo"), default=True)

    class Meta:
        verbose_name = _("sistema externo")
        verbose_name_plural = _("sistemas externos")
        ordering = ["nombre"]

    def __str__(self) -> str:
        return self.nombre


class CuentaExterna(models.Model):
    """Identificador de un usuario de Django en un sistema externo."""

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="cuentas_externas",
    )
    sistema = models.ForeignKey(
        SistemaExterno,
        on_delete=models.CASCADE,
        related_name="cuentas",
    )
    identificador = models.CharField(_("identificador"), max_length=100)
    activo = models.BooleanField(_("activo"), default=True)

    class Meta:
        verbose_name = _("cuenta externa")
        verbose_name_plural = _("cuentas externas")
        ordering = ["sistema", "identificador"]
        constraints = [
            models.UniqueConstraint(
                fields=["sistema", "identificador"],
                name="cuenta_externa_unica_por_sistema",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.usuario} en {self.sistema}: {self.identificador}"


class RolContacto(models.Model):
    """Carácter con el que un contacto participa en una causa."""

    nombre = models.CharField(_("nombre"), max_length=100, unique=True)
    tipo_contacto = models.CharField(
        _("tipo de contacto"),
        max_length=20,
        choices=TipoContacto.choices,
        blank=True,
        help_text=_("Si se indica, el rol sólo se ofrece para ese tipo."),
    )

    class Meta:
        verbose_name = _("rol de contacto")
        verbose_name_plural = _("roles de contacto")
        ordering = ["nombre"]

    def __str__(self) -> str:
        return self.nombre


class Causa(RegistroAuditado):
    """Causa judicial o administrativa, con o sin sistema externo."""

    estudio = models.ForeignKey(
        "users.Estudio",
        on_delete=models.PROTECT,
        related_name="causas",
        verbose_name=_("estudio"),
    )
    tipo = models.CharField(
        _("tipo"),
        max_length=20,
        choices=TipoCausa.choices,
        default=TipoCausa.JUDICIAL,
    )
    numero = models.CharField(_("número"), max_length=100, db_index=True)
    caratula = models.CharField(_("carátula"), max_length=255, blank=True)
    estado = models.CharField(_("estado"), max_length=100, blank=True)
    fecha_ult_mov = models.DateField(
        _("último movimiento"),
        null=True,
        blank=True,
        db_index=True,
        editable=False,
        help_text=_("Fecha del último movimiento informada por el sistema externo."),
    )
    notas = models.TextField(_("notas"), blank=True)
    sistema = models.ForeignKey(
        SistemaExterno,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="causas",
        verbose_name=_("sistema externo"),
    )
    referencia_externa = models.CharField(
        _("referencia externa"),
        max_length=100,
        blank=True,
        help_text=_("Identificador de la causa en el sistema externo."),
    )
    juzgado = models.ForeignKey(
        "contactos.Contacto",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="causas_juzgado",
        limit_choices_to={"tipo": TipoContacto.JUZGADO},
        verbose_name=_("juzgado"),
    )
    secretaria = models.ForeignKey(
        "contactos.Secretaria",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="causas",
        verbose_name=_("secretaría"),
    )
    organismo = models.ForeignKey(
        "contactos.Contacto",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="causas_organismo",
        limit_choices_to={"tipo": TipoContacto.ORGANISMO},
        verbose_name=_("organismo"),
    )
    orden_tablero = models.IntegerField(_("orden en tablero"), default=0)
    inactiva_tablero = models.BooleanField(_("inactiva en tablero"), default=False)

    class Meta:
        verbose_name = _("causa")
        verbose_name_plural = _("causas")
        ordering = ["-actualizado"]
        constraints = [
            models.UniqueConstraint(
                fields=["estudio", "sistema", "referencia_externa"],
                condition=models.Q(sistema__isnull=False),
                name="causa_unica_por_sistema",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.numero} - {self.caratula}" if self.caratula else self.numero

    def save(self, *args, **kwargs) -> None:
        if self.estudio_id is None:
            if self.creado_por_id:
                self.estudio_id = self.creado_por.estudio_id
            else:
                from foros.users.models import Estudio  # noqa: PLC0415

                self.estudio = Estudio.obtener_por_defecto()
        super().save(*args, **kwargs)


class CausaUsuario(models.Model):
    """Abogado responsable de una causa."""

    causa = models.ForeignKey(Causa, on_delete=models.CASCADE, related_name="usuarios")
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="causas_asignadas",
    )

    class Meta:
        verbose_name = _("usuario de causa")
        verbose_name_plural = _("usuarios de causa")
        constraints = [
            models.UniqueConstraint(
                fields=["causa", "usuario"],
                name="causa_usuario_unico",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.usuario} en {self.causa}"


class CausaContacto(models.Model):
    """Vínculo entre una causa y un contacto, con su rol."""

    causa = models.ForeignKey(Causa, on_delete=models.CASCADE, related_name="contactos")
    contacto = models.ForeignKey(
        "contactos.Contacto",
        on_delete=models.CASCADE,
        related_name="vinculos_causa",
    )
    rol = models.ForeignKey(
        RolContacto,
        on_delete=models.PROTECT,
        related_name="vinculos",
    )
    autorizado_portal = models.BooleanField(
        _("autorizado para ver la causa"),
        default=False,
        db_index=True,
    )
    autorizado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        verbose_name=_("autorizado por"),
    )
    autorizado_en = models.DateTimeField(
        _("autorizado el"),
        null=True,
        blank=True,
    )

    class Meta:
        verbose_name = _("contacto de causa")
        verbose_name_plural = _("contactos de causa")
        ordering = ["rol__nombre", "contacto__nombre"]
        constraints = [
            models.UniqueConstraint(
                fields=["causa", "contacto", "rol"],
                name="causa_contacto_unico",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.contacto} ({self.rol}) en {self.causa}"


class CeldaTablero(RegistroAuditado):
    """Celda (pendiente o movimiento) de una causa en el tablero."""

    causa = models.ForeignKey(
        Causa,
        on_delete=models.CASCADE,
        related_name="celdas_tablero",
        verbose_name=_("causa"),
    )
    titulo = models.CharField(_("descripción breve"), max_length=255)
    descripcion = models.TextField(_("detalle"), blank=True)
    fecha = models.DateField(_("fecha"), null=True, blank=True, db_index=True)
    color = models.CharField(
        _("estado / color"),
        max_length=20,
        choices=ColorTablero.choices,
        default=ColorTablero.ROJO,
    )
    evento_origen = models.ForeignKey(
        "agenda.Evento",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="celdas_tablero",
        verbose_name=_("evento de agenda"),
    )
    orden = models.IntegerField(_("orden"), default=0)

    class Meta:
        verbose_name = _("celda de tablero")
        verbose_name_plural = _("celdas de tablero")
        ordering = ["orden", "fecha", "creado"]

    def __str__(self) -> str:
        return f"{self.titulo} ({self.get_color_display()})"


class EstadoFuncionGlobal(models.Model):
    """Estado global (instancia) de un módulo funcional."""

    codigo = models.CharField(
        _("código"),
        max_length=50,
        choices=Funcion.choices,
        unique=True,
    )
    activa = models.BooleanField(_("activa"), default=True)
    motivo = models.CharField(_("motivo"), max_length=255, blank=True)
    actualizado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        verbose_name=_("actualizado por"),
    )
    actualizado = models.DateTimeField(_("actualizado"), auto_now=True)

    class Meta:
        verbose_name = _("estado global de función")
        verbose_name_plural = _("estados globales de funciones")
        ordering = ["codigo"]

    def __str__(self) -> str:
        estado = "activa" if self.activa else "desactivada"
        return f"{self.codigo} ({estado})"


class EstadoFuncionEstudio(models.Model):
    """Configuración por estudio de un módulo funcional (plan y preferencia)."""

    estudio = models.ForeignKey(
        "users.Estudio",
        on_delete=models.CASCADE,
        related_name="estados_funciones",
        verbose_name=_("estudio"),
    )
    codigo = models.CharField(
        _("código"),
        max_length=50,
        choices=Funcion.choices,
    )
    habilitada_sistema = models.BooleanField(
        _("habilitada por el sistema"),
        default=True,
    )
    activa_estudio = models.BooleanField(
        _("activa en el estudio"),
        default=True,
    )
    actualizado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        verbose_name=_("actualizado por"),
    )
    actualizado = models.DateTimeField(_("actualizado"), auto_now=True)

    class Meta:
        verbose_name = _("estado de función por estudio")
        verbose_name_plural = _("estados de funciones por estudio")
        ordering = ["estudio", "codigo"]
        constraints = [
            models.UniqueConstraint(
                fields=["estudio", "codigo"],
                name="estado_funcion_estudio_unico",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.estudio} · {self.codigo}"
