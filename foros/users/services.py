"""Servicios de dominio para gestión de usuarios y roles de un estudio."""

from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING

from allauth.account.forms import ResetPasswordForm
from allauth.account.models import EmailAddress
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from foros.core.funciones import funcion_activa
from foros.core.funciones_catalogo import Funcion

from .models import MENSAJE_ULTIMO_ADMIN
from .models import Estudio
from .models import RolEstudio
from .models import TipoUsuario
from .models import User
from .models import _otros_administradores_activos_existen
from .permisos_catalogo import ROL_ADMINISTRADOR
from .permisos_catalogo import ROL_CLIENTE
from .permisos_catalogo import normalizar_permisos

if TYPE_CHECKING:
    from datetime import datetime

    from django.db.models import QuerySet
    from django.http import HttpRequest

    from foros.contactos.models import Contacto

MENSAJE_ROL_OTRO_ESTUDIO = "El rol seleccionado no pertenece a este estudio."
MENSAJE_USUARIO_OTRO_ESTUDIO = "El usuario no pertenece a tu estudio."
MENSAJE_AUTO_DESACTIVACION = "No podés desactivar tu propia cuenta."
MENSAJE_ELIMINAR_ROL_PREDEFINIDO = "No se pueden eliminar los roles predefinidos."
MENSAJE_ELIMINAR_ROL_ADMIN = "No se puede eliminar un rol administrador."
MENSAJE_ELIMINAR_ROL_EN_USO = (
    "No se puede eliminar un rol que tiene usuarios asignados."
)
MENSAJE_CLIENTE_SIN_CONTACTO = (
    "Un usuario de tipo cliente debe estar vinculado a un contacto de tipo cliente."
)
MENSAJE_CONTACTO_YA_VINCULADO = (
    "Ese contacto ya está vinculado a otro usuario de portal."
)
MENSAJE_CONTACTO_INVALIDO = (
    "El contacto debe ser de tipo cliente y pertenecer al mismo estudio."
)
MENSAJE_ULTIMO_SUPERUSUARIO = (
    "El sistema debe tener al menos un superusuario activo."
)
MENSAJE_ULTIMO_ESTUDIO_ACTIVO = "El sistema debe tener al menos un estudio activo."
MENSAJE_CLIENTE_PRIVILEGIOS = (
    "Un usuario de tipo cliente no puede ser superusuario ni staff."
)
MENSAJE_PORTAL_CLIENTES_DESACTIVADO = (
    "El módulo «Portal de clientes» se encuentra desactivado para este estudio."
)


def administradores_activos_qs(
    estudio: Estudio,
    *,
    excluir_pk: int | None = None,
) -> QuerySet[User]:
    """Devuelve el queryset exacto de administradores activos del estudio."""
    qs = User.objects.filter(estudio=estudio, is_active=True).select_related("rol")
    if excluir_pk is not None:
        qs = qs.exclude(pk=excluir_pk)
    ids = [usuario.pk for usuario in qs if usuario.es_administrador_estudio()]
    return User.objects.filter(pk__in=ids).select_related("rol")


def asegurar_otro_administrador_activo(
    estudio: Estudio,
    *,
    excluir_usuario: User,
) -> None:
    """Lanza ``ValidationError`` si no queda otro administrador activo."""
    if not _otros_administradores_activos_existen(
        estudio.pk,
        excluir_pk=excluir_usuario.pk,
    ):
        raise ValidationError(MENSAJE_ULTIMO_ADMIN)


def _sincronizar_email_address(usuario: User, email: str) -> None:
    if not email:
        return
    EmailAddress.objects.filter(user=usuario).update(primary=False)
    email_obj, creado = EmailAddress.objects.get_or_create(
        user=usuario,
        email=email,
        defaults={"verified": True, "primary": True},
    )
    if not creado:
        email_obj.verified = True
        email_obj.primary = True
        email_obj.save(update_fields=["verified", "primary"])


def _validar_contacto_para_cliente(
    *,
    estudio: Estudio,
    contacto: Contacto | None,
    excluir_usuario_pk: int | None = None,
) -> Contacto:
    if contacto is None:
        raise ValidationError({"contacto": MENSAJE_CLIENTE_SIN_CONTACTO})
    if contacto.estudio_id != estudio.pk or contacto.tipo != "cliente":
        raise ValidationError({"contacto": MENSAJE_CONTACTO_INVALIDO})
    existente = User.objects.filter(contacto=contacto)
    if excluir_usuario_pk is not None:
        existente = existente.exclude(pk=excluir_usuario_pk)
    if existente.exists():
        raise ValidationError({"contacto": MENSAJE_CONTACTO_YA_VINCULADO})
    return contacto


def purgar_clientes_expirados(
    *,
    estudio: Estudio | None = None,
    ahora: datetime | None = None,
) -> int:
    """Elimina físicamente las cuentas de tipo cliente cuyo TTL venció."""
    referencia = ahora or timezone.now()
    qs = User.objects.filter(
        tipo=TipoUsuario.CLIENTE,
        expira_en__isnull=False,
        expira_en__lte=referencia,
    )
    if estudio is not None:
        qs = qs.filter(estudio=estudio)
    cantidad = qs.count()
    if cantidad:
        qs.delete()
    return cantidad


def crear_usuario_en_estudio(  # noqa: PLR0913
    *,
    estudio: Estudio,
    username: str,
    name: str,
    email: str,
    rol: RolEstudio | None = None,
    tipo: str = TipoUsuario.MIEMBRO,
    contacto: Contacto | None = None,
    permisos_extra: list[str] | None = None,
    permisos_denegados: list[str] | None = None,
    password: str = "",
    enviar_invitacion: bool = True,
    request: HttpRequest | None = None,
    expira_en: datetime | None = None,
    duracion_horas: int | None = None,
) -> User:
    """Crea un usuario dentro del estudio con clave inicial o invitación por email."""
    if tipo == TipoUsuario.CLIENTE:
        if not funcion_activa(Funcion.PORTAL_CLIENTES.value, estudio=estudio):
            raise ValidationError(MENSAJE_PORTAL_CLIENTES_DESACTIVADO)
        contacto_validado: Contacto | None = _validar_contacto_para_cliente(
            estudio=estudio,
            contacto=contacto,
        )
        rol_final = estudio.obtener_o_crear_rol_predefinido(ROL_CLIENTE)
        extra: list[str] = []
        denegados: list[str] = []
        if expira_en is not None:
            expira_final: datetime | None = expira_en
        else:
            horas = (
                duracion_horas
                if duracion_horas is not None
                else getattr(settings, "CLIENTE_TTL_HORAS_DEFECTO", 24)
            )
            expira_final = timezone.now() + timedelta(hours=horas)
    else:
        if rol is None or rol.estudio_id != estudio.pk:
            raise ValidationError({"rol": MENSAJE_ROL_OTRO_ESTUDIO})
        contacto_validado = None
        rol_final = rol
        extra = normalizar_permisos(permisos_extra)
        denegados = [
            codigo
            for codigo in normalizar_permisos(permisos_denegados)
            if codigo not in extra
        ]
        expira_final = None

    with transaction.atomic():
        usuario = User(
            username=username.strip(),
            name=name.strip(),
            email=email.strip(),
            estudio=estudio,
            tipo=tipo,
            contacto=contacto_validado,
            rol=rol_final,
            permisos_extra=extra,
            permisos_denegados=denegados,
            expira_en=expira_final,
            is_active=True,
        )
        if password:
            usuario.set_password(password)
        else:
            usuario.set_unusable_password()
        usuario.save()

        if usuario.email:
            _sincronizar_email_address(usuario, usuario.email)

    if not password and enviar_invitacion and usuario.email and request is not None:
        reset_form = ResetPasswordForm(data={"email": usuario.email})
        if reset_form.is_valid():
            reset_form.save(request)

    return usuario


def actualizar_usuario_en_estudio(  # noqa: PLR0913
    usuario: User,
    *,
    name: str,
    email: str,
    rol: RolEstudio | None = None,
    tipo: str | None = None,
    contacto: Contacto | None = None,
    permisos_extra: list[str] | None = None,
    permisos_denegados: list[str] | None = None,
    expira_en: datetime | None = None,
) -> User:
    """Actualiza datos, tipo, rol y ajustes de permisos de un usuario del estudio."""
    tipo_final = tipo if tipo is not None else usuario.tipo
    if tipo_final == TipoUsuario.CLIENTE:
        if not usuario.es_cliente and not funcion_activa(
            Funcion.PORTAL_CLIENTES.value,
            estudio=usuario.estudio,
        ):
            raise ValidationError(MENSAJE_PORTAL_CLIENTES_DESACTIVADO)
        contacto_validado: Contacto | None = _validar_contacto_para_cliente(
            estudio=usuario.estudio,
            contacto=contacto,
            excluir_usuario_pk=usuario.pk,
        )
        rol_final = usuario.estudio.obtener_o_crear_rol_predefinido(ROL_CLIENTE)
        extra: list[str] = []
        denegados: list[str] = []
        if expira_en is not None:
            expira_final: datetime | None = expira_en
        elif usuario.expira_en is not None:
            expira_final = usuario.expira_en
        else:
            horas = getattr(settings, "CLIENTE_TTL_HORAS_DEFECTO", 24)
            expira_final = timezone.now() + timedelta(hours=horas)
    else:
        if rol is None or rol.estudio_id != usuario.estudio_id:
            raise ValidationError({"rol": MENSAJE_ROL_OTRO_ESTUDIO})
        contacto_validado = None
        rol_final = rol
        extra = normalizar_permisos(permisos_extra)
        denegados = [
            codigo
            for codigo in normalizar_permisos(permisos_denegados)
            if codigo not in extra
        ]
        expira_final = None

    email_limpio = email.strip()
    with transaction.atomic():
        usuario.name = name.strip()
        usuario.email = email_limpio
        usuario.tipo = tipo_final
        usuario.contacto = contacto_validado
        usuario.rol = rol_final
        usuario.permisos_extra = extra
        usuario.permisos_denegados = denegados
        usuario.expira_en = expira_final
        usuario.full_clean()
        usuario.save()
        if email_limpio:
            _sincronizar_email_address(usuario, email_limpio)

    return usuario


def cambiar_estado_usuario(
    *,
    actor: User,
    objetivo: User,
    activo: bool,
) -> User:
    """Activa o desactiva lógicamente a un usuario preservando invariantes."""
    if objetivo.estudio_id != actor.estudio_id:
        raise ValidationError(MENSAJE_USUARIO_OTRO_ESTUDIO)
    if actor.pk == objetivo.pk and not activo:
        raise ValidationError(MENSAJE_AUTO_DESACTIVACION)
    if not activo and objetivo.es_administrador_estudio():
        asegurar_otro_administrador_activo(
            objetivo.estudio,
            excluir_usuario=objetivo,
        )

    objetivo.is_active = activo
    objetivo.save(update_fields=["is_active"])
    return objetivo


def eliminar_rol_estudio(rol: RolEstudio) -> None:
    """Elimina un rol personalizado que no sea administrador ni tenga usuarios."""
    if rol.es_predefinido:
        raise ValidationError(MENSAJE_ELIMINAR_ROL_PREDEFINIDO)
    if rol.es_administrador:
        raise ValidationError(MENSAJE_ELIMINAR_ROL_ADMIN)
    if rol.usuarios.exists():
        raise ValidationError(MENSAJE_ELIMINAR_ROL_EN_USO)
    rol.delete()


def asegurar_otro_superusuario_activo(*, excluir_usuario: User) -> None:
    """Lanza ``ValidationError`` si no queda otro superusuario activo."""
    existe = (
        User.objects.filter(is_active=True, is_superuser=True)
        .exclude(pk=excluir_usuario.pk)
        .exists()
    )
    if not existe:
        raise ValidationError(MENSAJE_ULTIMO_SUPERUSUARIO)


def crear_estudio_con_admin(  # noqa: PLR0913
    *,
    nombre: str,
    slug: str,
    activo: bool = True,
    admin_username: str = "",
    admin_name: str = "",
    admin_email: str = "",
    admin_password: str = "",
    request: HttpRequest | None = None,
) -> tuple[Estudio, User | None]:
    """Crea un estudio y opcionalmente su primer usuario administrador."""
    with transaction.atomic():
        estudio = Estudio.objects.create(
            nombre=nombre.strip(),
            slug=slug.strip(),
            activo=activo,
        )
        admin_creado: User | None = None
        if admin_username.strip():
            rol_admin = estudio.obtener_o_crear_rol_predefinido(ROL_ADMINISTRADOR)
            admin_creado = crear_usuario_en_estudio(
                estudio=estudio,
                username=admin_username,
                name=admin_name,
                email=admin_email,
                rol=rol_admin,
                password=admin_password,
                enviar_invitacion=not admin_password,
                request=request,
            )
    return estudio, admin_creado


def cambiar_estado_estudio(*, estudio: Estudio, activo: bool) -> Estudio:
    """Activa o desactiva un estudio protegiendo al último estudio activo."""
    if not activo:
        otros = Estudio.objects.filter(activo=True).exclude(pk=estudio.pk).exists()
        if not otros:
            raise ValidationError(MENSAJE_ULTIMO_ESTUDIO_ACTIVO)
    estudio.activo = activo
    estudio.save(update_fields=["activo", "actualizado"])
    return estudio


def crear_usuario_global(  # noqa: PLR0913
    *,
    estudio: Estudio,
    username: str,
    name: str,
    email: str,
    tipo: str,
    rol: RolEstudio | None = None,
    contacto: Contacto | None = None,
    is_superuser: bool = False,
    is_staff: bool = False,
    password: str = "",
    duracion_horas: int | None = None,
    request: HttpRequest | None = None,
) -> User:
    """Crea un usuario desde el panel global de superusuarios."""
    if tipo == TipoUsuario.CLIENTE and (is_superuser or is_staff):
        raise ValidationError(MENSAJE_CLIENTE_PRIVILEGIOS)

    with transaction.atomic():
        usuario = crear_usuario_en_estudio(
            estudio=estudio,
            username=username,
            name=name,
            email=email,
            rol=rol,
            tipo=tipo,
            contacto=contacto,
            password=password,
            enviar_invitacion=not password,
            request=request,
            duracion_horas=duracion_horas,
        )
        if is_superuser or is_staff:
            usuario.is_superuser = is_superuser
            usuario.is_staff = is_staff
            usuario.save(update_fields=["is_superuser", "is_staff"])
    return usuario


def actualizar_usuario_global(  # noqa: PLR0913
    *,
    actor: User,
    objetivo: User,
    estudio: Estudio,
    name: str,
    email: str,
    tipo: str,
    rol: RolEstudio | None = None,
    contacto: Contacto | None = None,
    expira_en: datetime | None = None,
    is_superuser: bool = False,
    is_staff: bool = False,
    is_active: bool = True,
) -> User:
    """Actualiza un usuario desde el panel global respetando invariantes."""
    if actor.pk == objetivo.pk and not is_active:
        raise ValidationError(MENSAJE_AUTO_DESACTIVACION)
    anterior = User.objects.filter(pk=objetivo.pk).first()
    if (
        anterior is not None
        and anterior.is_active
        and anterior.is_superuser
        and (not is_active or not is_superuser)
    ):
        asegurar_otro_superusuario_activo(excluir_usuario=objetivo)

    if tipo == TipoUsuario.CLIENTE:
        if is_superuser or is_staff:
            raise ValidationError(MENSAJE_CLIENTE_PRIVILEGIOS)
        if not objetivo.es_cliente and not funcion_activa(
            Funcion.PORTAL_CLIENTES.value,
            estudio=estudio,
        ):
            raise ValidationError(MENSAJE_PORTAL_CLIENTES_DESACTIVADO)
        contacto_validado: Contacto | None = _validar_contacto_para_cliente(
            estudio=estudio,
            contacto=contacto,
            excluir_usuario_pk=objetivo.pk,
        )
        rol_final = estudio.obtener_o_crear_rol_predefinido(ROL_CLIENTE)
        if expira_en is not None:
            expira_final: datetime | None = expira_en
        elif objetivo.expira_en is not None and objetivo.es_cliente:
            expira_final = objetivo.expira_en
        else:
            horas = getattr(settings, "CLIENTE_TTL_HORAS_DEFECTO", 24)
            expira_final = timezone.now() + timedelta(hours=horas)
        extra: list[str] = []
        denegados: list[str] = []
    else:
        if rol is None or rol.estudio_id != estudio.pk:
            raise ValidationError({"rol": MENSAJE_ROL_OTRO_ESTUDIO})
        contacto_validado = None
        rol_final = rol
        expira_final = None
        extra = objetivo.permisos_extra
        denegados = objetivo.permisos_denegados

    email_limpio = email.strip()
    with transaction.atomic():
        objetivo.estudio = estudio
        objetivo.name = name.strip()
        objetivo.email = email_limpio
        objetivo.tipo = tipo
        objetivo.contacto = contacto_validado
        objetivo.rol = rol_final
        objetivo.expira_en = expira_final
        objetivo.permisos_extra = extra
        objetivo.permisos_denegados = denegados
        objetivo.is_superuser = is_superuser
        objetivo.is_staff = is_staff
        objetivo.is_active = is_active
        objetivo.full_clean()
        objetivo.save()
        if email_limpio:
            _sincronizar_email_address(objetivo, email_limpio)
    return objetivo


def cambiar_estado_usuario_global(
    *,
    actor: User,
    objetivo: User,
    activo: bool,
) -> User:
    """Activa o desactiva un usuario desde el panel global."""
    if actor.pk == objetivo.pk and not activo:
        raise ValidationError(MENSAJE_AUTO_DESACTIVACION)
    if not activo:
        if objetivo.is_superuser:
            asegurar_otro_superusuario_activo(excluir_usuario=objetivo)
        if objetivo.es_administrador_estudio():
            asegurar_otro_administrador_activo(
                objetivo.estudio,
                excluir_usuario=objetivo,
            )
    objetivo.is_active = activo
    objetivo.save(update_fields=["is_active"])
    return objetivo
