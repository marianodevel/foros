"""Contactos del estudio y los datos propios de cada tipo.

``Contacto`` guarda lo común a todas las entidades con las que se trabaja y
cada tipo con datos adicionales tiene un modelo de detalle con relación
uno a uno. Un contacto tiene un solo tipo, fijado al crearlo.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from django.core.exceptions import ValidationError
from django.db import models
from django.utils.translation import gettext_lazy as _

from foros.core.models import RegistroAuditado

from .constants import TIPOS_INSTITUCIONALES
from .constants import TipoContacto
from .constants import TipoDomicilio
from .constants import TipoMedio


class Contacto(RegistroAuditado):
    estudio = models.ForeignKey(
        "users.Estudio",
        on_delete=models.PROTECT,
        related_name="contactos",
        verbose_name=_("estudio"),
    )
    tipo = models.CharField(_("tipo"), max_length=20, choices=TipoContacto.choices)
    nombre = models.CharField(_("nombre"), max_length=255, db_index=True)
    notas = models.TextField(_("notas"), blank=True)
    activo = models.BooleanField(_("activo"), default=True)

    class Meta:
        verbose_name = _("contacto")
        verbose_name_plural = _("contactos")
        ordering = ["nombre"]
        constraints = [
            models.UniqueConstraint(
                fields=["estudio", "tipo", "nombre"],
                condition=models.Q(tipo__in=TIPOS_INSTITUCIONALES),
                name="contacto_institucional_nombre_unico",
            ),
            models.CheckConstraint(
                condition=models.Q(activo=True)
                | ~models.Q(tipo__in=TIPOS_INSTITUCIONALES),
                name="contacto_institucional_siempre_activo",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.nombre} ({self.get_tipo_display()})"

    @property
    def es_institucional(self) -> bool:
        """Los contactos institucionales no se dan de baja lógica."""
        return self.tipo in TIPOS_INSTITUCIONALES

    def save(self, *args, **kwargs) -> None:
        if self.estudio_id is None:
            if self.creado_por_id:
                self.estudio_id = self.creado_por.estudio_id
            else:
                from foros.users.models import Estudio  # noqa: PLC0415

                self.estudio = Estudio.obtener_por_defecto()
        if self.es_institucional:
            self.activo = True
        super().save(*args, **kwargs)

    def detalle_de(self, tipo: str) -> DetalleContacto | None:
        """Devuelve el detalle del tipo indicado, si existe.

        Al cambiar el tipo de un contacto se conserva el detalle anterior por
        si se vuelve a ese tipo; sólo se muestra y edita el detalle actual.
        """
        relacion = RELACIONES_DETALLE.get(tipo)
        if relacion is None:
            return None
        try:
            return getattr(self, relacion)
        except models.ObjectDoesNotExist:
            return None

    @property
    def detalle(self) -> DetalleContacto | None:
        """Devuelve el detalle que corresponde al tipo actual, si ya existe."""
        return self.detalle_de(self.tipo)


RELACIONES_DETALLE: dict[str, str] = {
    TipoContacto.CLIENTE: "cliente",
    TipoContacto.CONTRAPARTE: "contraparte",
    TipoContacto.JUZGADO: "juzgado",
    TipoContacto.PERITO: "perito",
}


class DetalleContacto(models.Model):
    """Base de los datos propios de un tipo de contacto."""

    tipo_esperado: str = ""

    if TYPE_CHECKING:
        contacto: Contacto
        contacto_id: int

    class Meta:
        abstract = True

    def __str__(self) -> str:
        return str(self.contacto)

    def clean(self) -> None:
        super().clean()
        if self.contacto_id and self.contacto.tipo != self.tipo_esperado:
            raise ValidationError(
                {
                    "contacto": _(
                        "Este detalle sólo corresponde a contactos de tipo %(tipo)s.",
                    )
                    % {"tipo": TipoContacto(self.tipo_esperado).label},
                },
            )


class DatosCliente(DetalleContacto):
    tipo_esperado = TipoContacto.CLIENTE

    contacto = models.OneToOneField(
        Contacto,
        primary_key=True,
        on_delete=models.CASCADE,
        related_name="cliente",
    )
    dni = models.CharField(_("DNI"), max_length=20, blank=True)
    cuil = models.CharField(_("CUIL"), max_length=20, blank=True)
    empleadora = models.ForeignKey(
        Contacto,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="empleados",
        limit_choices_to={"tipo": TipoContacto.TERCERO},
        verbose_name=_("empleadora"),
    )

    class Meta:
        verbose_name = _("datos de cliente")
        verbose_name_plural = _("datos de cliente")


class DatosContraparte(DetalleContacto):
    tipo_esperado = TipoContacto.CONTRAPARTE

    contacto = models.OneToOneField(
        Contacto,
        primary_key=True,
        on_delete=models.CASCADE,
        related_name="contraparte",
    )
    dni = models.CharField(_("DNI"), max_length=20, blank=True)

    class Meta:
        verbose_name = _("datos de contraparte")
        verbose_name_plural = _("datos de contraparte")


class DatosJuzgado(DetalleContacto):
    tipo_esperado = TipoContacto.JUZGADO

    contacto = models.OneToOneField(
        Contacto,
        primary_key=True,
        on_delete=models.CASCADE,
        related_name="juzgado",
    )
    instancia = models.CharField(_("instancia"), max_length=100, blank=True)
    fuero = models.CharField(_("fuero"), max_length=100, blank=True)

    class Meta:
        verbose_name = _("datos de juzgado")
        verbose_name_plural = _("datos de juzgado")


class DatosPerito(DetalleContacto):
    tipo_esperado = TipoContacto.PERITO

    contacto = models.OneToOneField(
        Contacto,
        primary_key=True,
        on_delete=models.CASCADE,
        related_name="perito",
    )
    especialidad = models.CharField(_("especialidad"), max_length=150, blank=True)

    class Meta:
        verbose_name = _("datos de perito")
        verbose_name_plural = _("datos de perito")


class Domicilio(models.Model):
    contacto = models.ForeignKey(
        Contacto,
        on_delete=models.CASCADE,
        related_name="domicilios",
    )
    tipo = models.CharField(
        _("tipo"),
        max_length=20,
        choices=TipoDomicilio.choices,
        default=TipoDomicilio.REAL,
    )
    calle = models.CharField(_("dirección"), max_length=255)
    numero = models.CharField(_("número"), max_length=20, blank=True)
    piso = models.CharField(_("piso"), max_length=10, blank=True)
    departamento = models.CharField(_("departamento"), max_length=10, blank=True)
    localidad = models.CharField(_("localidad"), max_length=150, blank=True)
    provincia = models.CharField(_("provincia"), max_length=100, blank=True)
    codigo_postal = models.CharField(_("código postal"), max_length=20, blank=True)

    class Meta:
        verbose_name = _("domicilio")
        verbose_name_plural = _("domicilios")

    def __str__(self) -> str:
        partes = [self.calle, self.numero]
        return " ".join(parte for parte in partes if parte)


class MedioContacto(models.Model):
    contacto = models.ForeignKey(
        Contacto,
        on_delete=models.CASCADE,
        related_name="medios",
    )
    tipo = models.CharField(_("tipo"), max_length=25, choices=TipoMedio.choices)
    valor = models.CharField(_("valor"), max_length=255)
    etiqueta = models.CharField(_("etiqueta"), max_length=100, blank=True)

    class Meta:
        verbose_name = _("medio de contacto")
        verbose_name_plural = _("medios de contacto")

    def __str__(self) -> str:
        return f"{self.get_tipo_display()}: {self.valor}"


class Matricula(models.Model):
    abogado = models.ForeignKey(
        Contacto,
        on_delete=models.CASCADE,
        related_name="matriculas",
        limit_choices_to={"tipo": TipoContacto.ABOGADO},
    )
    colegio = models.CharField(_("colegio"), max_length=200)
    jurisdiccion = models.CharField(_("jurisdicción"), max_length=100)
    tomo = models.CharField(_("tomo"), max_length=20)
    folio = models.CharField(_("folio"), max_length=20)

    class Meta:
        verbose_name = _("matrícula")
        verbose_name_plural = _("matrículas")
        ordering = ["colegio", "tomo", "folio"]
        constraints = [
            models.UniqueConstraint(
                fields=["colegio", "tomo", "folio"],
                name="matricula_unica_por_colegio",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.colegio} - Tomo {self.tomo}, Folio {self.folio}"


class Secretaria(models.Model):
    juzgado = models.ForeignKey(
        Contacto,
        on_delete=models.CASCADE,
        related_name="secretarias",
        limit_choices_to={"tipo": TipoContacto.JUZGADO},
    )
    nombre = models.CharField(_("nombre"), max_length=150)
    email = models.EmailField(_("email"), blank=True)
    telefono = models.CharField(_("teléfono"), max_length=50, blank=True)

    class Meta:
        verbose_name = _("secretaría")
        verbose_name_plural = _("secretarías")
        ordering = ["juzgado", "nombre"]
        constraints = [
            models.UniqueConstraint(
                fields=["juzgado", "nombre"],
                name="secretaria_unica_por_juzgado",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.nombre} ({self.juzgado.nombre})"
