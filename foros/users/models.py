from __future__ import annotations

from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from .permisos_catalogo import PERMISOS_ADMINISTRACION
from .permisos_catalogo import PERMISOS_VALIDOS
from .permisos_catalogo import ROL_ABOGADO
from .permisos_catalogo import ROL_ADMINISTRADOR
from .permisos_catalogo import ROL_CLIENTE
from .permisos_catalogo import ROLES_PREDEFINIDOS
from .permisos_catalogo import PermisoEstudio
from .permisos_catalogo import normalizar_permisos

MENSAJE_ULTIMO_ADMIN = "El estudio debe tener al menos un administrador activo."
MENSAJE_CLIENTE_SUPERUSER = "Un usuario de tipo cliente no puede ser superusuario."
MENSAJE_CLIENTE_ROL_ADMIN = (
    "Un usuario de tipo cliente no puede tener un rol de administrador."
)
MENSAJE_CONTACTO_CLIENTE_INVALIDO = (
    "El contacto vinculado debe ser de tipo cliente y pertenecer al mismo estudio."
)
CAMPOS_INVARIANTES_ADMIN = frozenset(
    {
        "is_active",
        "is_superuser",
        "tipo",
        "rol",
        "rol_id",
        "estudio",
        "estudio_id",
        "permisos_extra",
        "permisos_denegados",
    },
)


class TipoUsuario(models.TextChoices):
    MIEMBRO = "miembro", _("Miembro del estudio")
    CLIENTE = "cliente", _("Cliente")


def _otros_administradores_activos_existen(
    estudio_id: int,
    *,
    excluir_pk: int | None = None,
) -> bool:
    qs = User.objects.filter(estudio_id=estudio_id, is_active=True).select_related(
        "rol",
    )
    if excluir_pk is not None:
        qs = qs.exclude(pk=excluir_pk)
    return any(usuario.es_administrador_estudio() for usuario in qs)


class Estudio(models.Model):
    """Estudio jurídico al que pertenecen usuarios, causas, agenda y contactos."""

    SLUG_POR_DEFECTO = "principal"
    NOMBRE_POR_DEFECTO = "Estudio Principal"

    nombre = models.CharField(_("nombre"), max_length=150)
    slug = models.SlugField(_("slug"), max_length=100, unique=True)
    activo = models.BooleanField(_("activo"), default=True)
    creado = models.DateTimeField(_("creado"), auto_now_add=True)
    actualizado = models.DateTimeField(_("actualizado"), auto_now=True)

    class Meta:
        verbose_name = _("estudio")
        verbose_name_plural = _("estudios")
        ordering = ["nombre"]

    def __str__(self) -> str:
        return self.nombre

    def save(self, *args, **kwargs) -> None:
        es_nuevo = self._state.adding
        super().save(*args, **kwargs)
        if es_nuevo:
            self.crear_roles_por_defecto()

    @classmethod
    def obtener_por_defecto(cls) -> Estudio:
        estudio, creado = cls.objects.get_or_create(
            slug=cls.SLUG_POR_DEFECTO,
            defaults={"nombre": cls.NOMBRE_POR_DEFECTO},
        )
        if creado:
            estudio.crear_roles_por_defecto()
        return estudio

    def crear_roles_por_defecto(self) -> dict[str, RolEstudio]:
        roles: dict[str, RolEstudio] = {}
        for nombre, definicion in ROLES_PREDEFINIDOS.items():
            rol, _ = RolEstudio.objects.get_or_create(
                estudio=self,
                nombre=nombre,
                defaults={
                    "descripcion": str(definicion["descripcion"]),
                    "es_administrador": bool(definicion["es_administrador"]),
                    "es_predefinido": True,
                    "permisos": list(definicion["permisos"]),  # type: ignore[arg-type]
                },
            )
            roles[nombre] = rol
        return roles

    def obtener_o_crear_rol_predefinido(self, nombre: str) -> RolEstudio:
        definicion = ROLES_PREDEFINIDOS[nombre]
        rol, _ = RolEstudio.objects.get_or_create(
            estudio=self,
            nombre=nombre,
            defaults={
                "descripcion": str(definicion["descripcion"]),
                "es_administrador": bool(definicion["es_administrador"]),
                "es_predefinido": True,
                "permisos": list(definicion["permisos"]),  # type: ignore[arg-type]
            },
        )
        return rol


class RolEstudio(models.Model):
    """Rol con permisos configurables dentro de un estudio."""

    estudio = models.ForeignKey(
        Estudio,
        on_delete=models.CASCADE,
        related_name="roles",
        verbose_name=_("estudio"),
    )
    nombre = models.CharField(_("nombre"), max_length=100)
    descripcion = models.CharField(_("descripción"), max_length=255, blank=True)
    es_administrador = models.BooleanField(_("es administrador"), default=False)
    es_predefinido = models.BooleanField(_("es predefinido"), default=False)
    permisos = models.JSONField(_("permisos"), default=list, blank=True)

    class Meta:
        verbose_name = _("rol de estudio")
        verbose_name_plural = _("roles de estudio")
        ordering = ["estudio", "-es_administrador", "nombre"]
        constraints = [
            models.UniqueConstraint(
                fields=["estudio", "nombre"],
                name="rol_estudio_nombre_unico",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.nombre} ({self.estudio})"

    def save(self, *args, **kwargs) -> None:
        self.permisos = self._permisos_normalizados()
        self._validar_invariante_admin()
        super().save(*args, **kwargs)

    def clean(self) -> None:
        super().clean()
        self.permisos = self._permisos_normalizados()
        self._validar_invariante_admin()

    def _permisos_normalizados(self) -> list[str]:
        permisos = set(normalizar_permisos(self.permisos))
        if self.es_administrador:
            permisos.update(PERMISOS_ADMINISTRACION)
        return normalizar_permisos(permisos)

    def _validar_invariante_admin(self) -> None:
        codigo_admin = PermisoEstudio.ADMINISTRAR_USUARIOS.value
        if not self.pk or self.es_administrador or codigo_admin in self.permisos:
            return
        anterior = RolEstudio.objects.filter(pk=self.pk).first()
        if anterior is None or not (
            anterior.es_administrador or codigo_admin in anterior.permisos
        ):
            return
        usuarios_activos_del_rol = list(
            self.usuarios.filter(is_active=True).select_related("rol"),
        )
        if not usuarios_activos_del_rol:
            return
        ids_del_rol = {u.pk for u in usuarios_activos_del_rol}
        otros = (
            User.objects.filter(estudio_id=anterior.estudio_id, is_active=True)
            .exclude(pk__in=ids_del_rol)
            .select_related("rol")
        )
        queda_admin = any(u.es_administrador_estudio() for u in otros) or any(
            u.is_superuser
            or (
                codigo_admin in set(u.permisos_extra)
                and codigo_admin not in set(u.permisos_denegados)
            )
            for u in usuarios_activos_del_rol
        )
        if not queda_admin:
            raise ValidationError(MENSAJE_ULTIMO_ADMIN)


class User(AbstractUser):
    """
    Default custom user model for foros.
    If adding fields that need to be filled at user signup,
    check forms.SignupForm and forms.SocialSignupForms accordingly.
    """

    # First and last name do not cover name patterns around the globe
    name = models.CharField(_("Name of User"), blank=True, max_length=255)
    first_name = None  # type: ignore[assignment]
    last_name = None  # type: ignore[assignment]
    estudio = models.ForeignKey(
        Estudio,
        on_delete=models.PROTECT,
        related_name="usuarios",
        verbose_name=_("estudio"),
    )
    tipo = models.CharField(
        _("tipo de usuario"),
        max_length=20,
        choices=TipoUsuario.choices,
        default=TipoUsuario.MIEMBRO,
        db_index=True,
    )
    contacto = models.OneToOneField(
        "contactos.Contacto",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="usuario_portal",
        limit_choices_to={"tipo": "cliente"},
        verbose_name=_("contacto cliente"),
    )
    expira_en = models.DateTimeField(
        _("expira el"),
        null=True,
        blank=True,
        db_index=True,
    )
    rol = models.ForeignKey(
        RolEstudio,
        on_delete=models.PROTECT,
        related_name="usuarios",
        verbose_name=_("rol"),
    )
    permisos_extra = models.JSONField(
        _("permisos adicionales"),
        default=list,
        blank=True,
    )
    permisos_denegados = models.JSONField(
        _("permisos denegados"),
        default=list,
        blank=True,
    )

    def get_absolute_url(self) -> str:
        """Get URL for user's detail view.

        Returns:
            str: URL for user detail.

        """
        return reverse("users:detail", kwargs={"username": self.username})

    @property
    def es_cliente(self) -> bool:
        return self.tipo == TipoUsuario.CLIENTE

    @property
    def esta_expirado(self) -> bool:
        return bool(
            self.es_cliente
            and self.expira_en is not None
            and self.expira_en <= timezone.now(),
        )

    def _permisos_calculados(
        self,
        *,
        is_active: bool,
        is_superuser: bool,
        rol: RolEstudio,
        permisos_extra: list[str],
        permisos_denegados: list[str],
    ) -> frozenset[str]:
        if not is_active or self.esta_expirado:
            return frozenset()
        if self.es_cliente:
            return frozenset({PermisoEstudio.CAUSAS_VER.value})
        if is_superuser:
            return PERMISOS_VALIDOS
        base = set(normalizar_permisos(rol.permisos))
        if rol.es_administrador:
            base.update(PERMISOS_ADMINISTRACION)
        extra = set(normalizar_permisos(permisos_extra))
        denegados = set(normalizar_permisos(permisos_denegados))
        return frozenset((base | extra) - denegados)

    def permisos_efectivos(self) -> frozenset[str]:
        return self._permisos_calculados(
            is_active=self.is_active,
            is_superuser=self.is_superuser,
            rol=self.rol,
            permisos_extra=self.permisos_extra,
            permisos_denegados=self.permisos_denegados,
        )

    def tiene_permiso(self, codigo: str) -> bool:
        return codigo in self.permisos_efectivos()

    def es_administrador_estudio(self) -> bool:
        if not self.is_active or self.es_cliente:
            return False
        if self.is_superuser:
            return True
        efectivos = self.permisos_efectivos()
        return (
            PermisoEstudio.ADMINISTRAR_USUARIOS.value in efectivos
            or (
                self.rol.es_administrador
                and PermisoEstudio.ADMINISTRAR_USUARIOS.value
                not in set(self.permisos_denegados)
            )
        )

    def _normalizar_ajustes_permisos(self) -> None:
        if self.es_cliente:
            self.permisos_extra = []
            self.permisos_denegados = []
            return
        extra = normalizar_permisos(self.permisos_extra)
        denegados = [
            codigo
            for codigo in normalizar_permisos(self.permisos_denegados)
            if codigo not in extra
        ]
        self.permisos_extra = extra
        self.permisos_denegados = denegados

    def _validar_usuario_cliente(self) -> None:
        if not self.es_cliente:
            return
        if self.is_superuser:
            raise ValidationError(MENSAJE_CLIENTE_SUPERUSER)
        if self.rol_id and self.rol.es_administrador:
            raise ValidationError({"rol": MENSAJE_CLIENTE_ROL_ADMIN})
        if self.contacto_id:
            if (
                self.contacto.estudio_id != self.estudio_id
                or self.contacto.tipo != "cliente"
            ):
                raise ValidationError({"contacto": MENSAJE_CONTACTO_CLIENTE_INVALIDO})

    def _validar_invariante_ultimo_admin(self) -> None:
        if not self.pk:
            return
        anterior = (
            User.objects.filter(pk=self.pk).select_related("rol", "estudio").first()
        )
        if anterior is None or not anterior.es_administrador_estudio():
            return
        # Si permanece activo en el mismo estudio y conserva condición de admin,
        # no se viola el invariante.
        mismo_estudio = self.estudio_id == anterior.estudio_id
        sigue_siendo_admin = mismo_estudio and self.es_administrador_estudio()
        if sigue_siendo_admin:
            return
        if not _otros_administradores_activos_existen(
            anterior.estudio_id,
            excluir_pk=self.pk,
        ):
            raise ValidationError(MENSAJE_ULTIMO_ADMIN)

    def _aplicar_expiracion_por_defecto(self) -> None:
        if self.es_cliente:
            if self.expira_en is None:
                horas = getattr(settings, "CLIENTE_TTL_HORAS_DEFECTO", 24)
                self.expira_en = timezone.now() + timedelta(hours=horas)
        else:
            self.expira_en = None

    def clean(self) -> None:
        super().clean()
        if self.estudio_id and self.rol_id and self.rol.estudio_id != self.estudio_id:
            raise ValidationError(
                {"rol": _("El rol debe pertenecer al mismo estudio del usuario.")},
            )
        if not self.es_cliente:
            self.contacto = None
        self._validar_usuario_cliente()
        self._aplicar_expiracion_por_defecto()
        self._normalizar_ajustes_permisos()
        if self.estudio_id and self.rol_id:
            self._validar_invariante_ultimo_admin()

    def save(self, *args, **kwargs) -> None:
        if self.estudio_id is None:
            self.estudio = Estudio.obtener_por_defecto()
        if self.rol_id is None:
            if self.es_cliente:
                nombre_rol = ROL_CLIENTE
            else:
                nombre_rol = ROL_ADMINISTRADOR if self.is_superuser else ROL_ABOGADO
            self.rol = self.estudio.obtener_o_crear_rol_predefinido(nombre_rol)
        if self.rol.estudio_id != self.estudio_id:
            raise ValidationError(
                {"rol": _("El rol debe pertenecer al mismo estudio del usuario.")},
            )
        if not self.es_cliente:
            self.contacto = None
        self._validar_usuario_cliente()
        self._aplicar_expiracion_por_defecto()
        self._normalizar_ajustes_permisos()
        update_fields = kwargs.get("update_fields")
        revisar_invariante = not self._state.adding and (
            update_fields is None
            or bool(CAMPOS_INVARIANTES_ADMIN.intersection(update_fields))
        )
        if revisar_invariante:
            self._validar_invariante_ultimo_admin()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        if self.pk and self.es_administrador_estudio():
            if not _otros_administradores_activos_existen(
                self.estudio_id,
                excluir_pk=self.pk,
            ):
                raise ValidationError(MENSAJE_ULTIMO_ADMIN)
        return super().delete(*args, **kwargs)
