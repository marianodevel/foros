"""Excepciones específicas de la integración con el Poder Judicial de la Nación."""

from __future__ import annotations


class ErrorPJN(Exception):  # noqa: N818
    """Error base de la integración con PJN."""


class SesionPJNExpirada(ErrorPJN):
    """La sesión o los tokens OIDC del PJN dejaron de ser válidos.

    El mensaje lleva un prefijo estable para poder reconocerlo incluso cuando
    Celery serializa la excepción como texto.
    """

    PREFIJO = "[SESION_PJN_EXPIRADA]"
    MENSAJE_POR_DEFECTO = "La sesión del PJN expiró. Volvé a iniciar sesión."

    def __init__(self, mensaje: str = "") -> None:
        detalle = mensaje.strip()
        if detalle.startswith(self.PREFIJO):
            detalle = detalle[len(self.PREFIJO) :].strip()
        super().__init__(f"{self.PREFIJO} {detalle or self.MENSAJE_POR_DEFECTO}")

    @classmethod
    def es_resultado(cls, resultado: object) -> bool:
        """Indica si un resultado de Celery corresponde a una sesión expirada."""
        return cls.PREFIJO in str(resultado or "")

    @classmethod
    def limpiar_mensaje(cls, resultado: object) -> str:
        """Quita el prefijo técnico para mostrar el mensaje al usuario."""
        mensaje = str(resultado or "").replace(cls.PREFIJO, "").strip()
        return mensaje or cls.MENSAJE_POR_DEFECTO


class SolicitudIncompletaPJN(ErrorPJN):
    """No se pudo completar una consulta contra el PJN."""


class RateLimitPJN(ErrorPJN):
    """El PJN respondió con límite de solicitudes (HTTP 429 o cuota agotada)."""


class RespuestaInesperadaPJN(ErrorPJN):
    """La respuesta del SSO o de la API de SCW no tiene el formato esperado."""
