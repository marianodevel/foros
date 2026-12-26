"""Agenda del estudio: eventos ligados a causas y citas independientes.

``Evento`` y ``Cita`` comparten la forma de una actividad (título, inicio,
fin, estado) pero son entidades distintas: el evento siempre cuelga de una
causa y la cita puede mencionar un contacto sin depender de ninguna.
"""

from __future__ import annotations

from django.core.exceptions import ValidationError
from django.db import models
from django.utils.translation import gettext_lazy as _

from foros.core.models import Causa
from foros.core.models import RegistroAuditado

from .constants import EstadoActividad
from .constants import TipoEvento


class Actividad(RegistroAuditado):
    """Base abstracta para lo que se agenda en un momento del tiempo."""

    titulo = models.CharField(_("título"), max_length=255)
    inicio = models.DateTimeField(_("inicio"), db_index=True)
    fin = models.DateTimeField(_("fin"), null=True, blank=True)
    todo_el_dia = models.BooleanField(_("todo el día"), default=False)
    estado = models.CharField(
        _("estado"),
        max_length=20,
        choices=EstadoActividad.choices,
        default=EstadoActividad.PENDIENTE,
    )
    notas = models.TextField(_("notas"), blank=True)

    class Meta:
        abstract = True
        ordering = ["inicio"]

    def __str__(self) -> str:
        return self.titulo

    def clean(self) -> None:
        super().clean()
        if self.inicio and self.fin and self.fin <= self.inicio:
            raise ValidationError(
                {"fin": _("El fin debe ser posterior al inicio.")},
            )


class Evento(Actividad):
    """Actividad de una causa: audiencia, vencimiento, plazo u otra."""

    causa = models.ForeignKey(
        Causa,
        on_delete=models.CASCADE,
        related_name="eventos",
        verbose_name=_("causa"),
    )
    tipo = models.CharField(
        _("tipo"),
        max_length=20,
        choices=TipoEvento.choices,
        default=TipoEvento.OTRO,
    )

    tipo_registro = "evento"

    class Meta(Actividad.Meta):
        verbose_name = _("evento")
        verbose_name_plural = _("eventos")


class Cita(Actividad):
    """Encuentro de la agenda que no depende de una causa."""

    estudio = models.ForeignKey(
        "users.Estudio",
        on_delete=models.PROTECT,
        related_name="citas",
        verbose_name=_("estudio"),
    )
    contacto = models.ForeignKey(
        "contactos.Contacto",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="citas",
        verbose_name=_("contacto"),
    )
    lugar = models.CharField(_("lugar"), max_length=255, blank=True)

    tipo_registro = "cita"

    class Meta(Actividad.Meta):
        verbose_name = _("cita")
        verbose_name_plural = _("citas")

    def save(self, *args, **kwargs) -> None:
        if self.estudio_id is None:
            if self.creado_por_id:
                self.estudio_id = self.creado_por.estudio_id
            else:
                from foros.users.models import Estudio  # noqa: PLC0415

                self.estudio = Estudio.obtener_por_defecto()
        super().save(*args, **kwargs)
