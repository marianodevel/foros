from django.db import models


class TipoContacto(models.TextChoices):
    CLIENTE = "cliente", "Cliente"
    CONTRAPARTE = "contraparte", "Contraparte"
    ABOGADO = "abogado", "Abogado"
    JUZGADO = "juzgado", "Juzgado"
    ORGANISMO = "organismo", "Organismo"
    PERITO = "perito", "Perito"
    TERCERO = "tercero", "Tercero / externo"


TIPOS_INSTITUCIONALES = (
    TipoContacto.JUZGADO,
    TipoContacto.ORGANISMO,
    TipoContacto.TERCERO,
)


class TipoDomicilio(models.TextChoices):
    REAL = "real", "Real"
    CONSTITUIDO = "constituido", "Constituido"
    LABORAL = "laboral", "Laboral"


class TipoMedio(models.TextChoices):
    TELEFONO = "telefono", "Teléfono"
    EMAIL = "email", "Email"
    DOMICILIO_ELECTRONICO = "domicilio_electronico", "Domicilio electrónico"
