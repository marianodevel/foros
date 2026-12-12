from django.db import models


class TipoCausa(models.TextChoices):
    JUDICIAL = "judicial", "Judicial"
    ADMINISTRATIVA = "administrativa", "Administrativa"


class EstadoCausa(models.TextChoices):
    """Valores sugeridos; el estado de una causa es texto libre.

    Los sistemas externos devuelven sus propios estados y no conviene
    descartarlos. El formulario ofrece estos valores como sugerencia.
    """

    EN_TRAMITE = "En trámite", "En trámite"
    SUSPENDIDA = "Suspendida", "Suspendida"
    ARCHIVADA = "Archivada", "Archivada"
    FINALIZADA = "Finalizada", "Finalizada"


class ColorTablero(models.TextChoices):
    ROJO = "rojo", "Pendiente"
    VERDE = "verde", "Completado"
    AZUL = "azul", "Esperando (actividad externa)"
    GRIS = "gris", "Desactivado o archivado"
