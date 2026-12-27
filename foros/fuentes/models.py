from __future__ import annotations

from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.contrib.postgres.indexes import GinIndex
from django.contrib.postgres.search import SearchVector
from django.contrib.postgres.search import SearchVectorField
from django.db import models


class Documento(models.Model):
    fuente = models.CharField(max_length=30)
    id_externo = models.CharField(max_length=200)
    tipo = models.CharField(max_length=100, blank=True)
    titulo = models.TextField(blank=True)
    resumen = models.TextField(blank=True)
    organismo = models.TextField(blank=True)
    fecha = models.DateField(null=True, blank=True)
    url = models.URLField(max_length=1000, blank=True)
    actualizado = models.DateTimeField(auto_now=True)
    texto = models.TextField(blank=True)
    datos = models.JSONField(default=dict, blank=True)
    # La mantiene PostgreSQL automáticamente: no hay que reindexar en Python.
    busqueda = models.GeneratedField(
        expression=SearchVector("titulo", "resumen", config="spanish"),
        output_field=SearchVectorField(),
        db_persist=True,
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["fuente", "id_externo"],
                name="doc_fuente_id_unico",
            ),
        ]
        indexes = [GinIndex(fields=["busqueda"], name="doc_busqueda_gin")]

    def __str__(self) -> str:
        return f"{self.fuente}: {self.titulo[:80]}"


class Cita(models.Model):
    """Vincula un documento a cualquier objeto del sistema (p. ej. una causa).

    Guarda una copia: el expediente conserva lo citado aunque la fuente cambie.
    """

    documento = models.ForeignKey(
        Documento,
        on_delete=models.PROTECT,
        related_name="citas",
    )
    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE)
    object_id = models.CharField(max_length=64)
    destino = GenericForeignKey("content_type", "object_id")
    titulo_citado = models.TextField()
    texto_citado = models.TextField(blank=True)
    url_citada = models.URLField(max_length=1000, blank=True)
    creada = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["content_type", "object_id"])]

    def __str__(self) -> str:
        return f"Cita #{self.pk}: {self.titulo_citado[:60]}"
