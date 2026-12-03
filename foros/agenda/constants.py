from django.db import models


class TipoEvento(models.TextChoices):
    AUDIENCIA = "audiencia", "Audiencia"
    VENCIMIENTO = "vencimiento", "Vencimiento"
    PLAZO = "plazo", "Plazo"
    OTRO = "otro", "Otro"


class EstadoActividad(models.TextChoices):
    PENDIENTE = "pendiente", "Pendiente"
    CUMPLIDO = "cumplido", "Cumplido"
    CANCELADO = "cancelado", "Cancelado"
