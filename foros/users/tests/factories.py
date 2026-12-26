from __future__ import annotations

from factory import Faker
from factory import LazyAttribute
from factory import Sequence
from factory import SubFactory
from factory import post_generation
from factory.django import DjangoModelFactory

from foros.users.models import Estudio
from foros.users.models import RolEstudio
from foros.users.models import User
from foros.users.permisos_catalogo import ROL_ABOGADO
from foros.users.permisos_catalogo import ROL_ADMINISTRADOR


class EstudioFactory(DjangoModelFactory[Estudio]):
    nombre = Sequence(lambda n: f"Estudio {n}")
    slug = Sequence(lambda n: f"estudio-{n}")
    activo = True

    class Meta:
        model = Estudio
        django_get_or_create = ["slug"]


class RolEstudioFactory(DjangoModelFactory[RolEstudio]):
    estudio = SubFactory(EstudioFactory)
    nombre = Sequence(lambda n: f"Rol {n}")
    descripcion = "Rol personalizado"
    es_administrador = False
    es_predefinido = False
    permisos: list[str] = []

    class Meta:
        model = RolEstudio
        django_get_or_create = ["estudio", "nombre"]


class UserFactory(DjangoModelFactory[User]):
    username = Faker("user_name")
    email = Faker("email")
    name = Faker("name")
    is_superuser = False
    estudio = LazyAttribute(lambda _: Estudio.obtener_por_defecto())
    rol = LazyAttribute(
        lambda o: o.estudio.obtener_o_crear_rol_predefinido(
            ROL_ADMINISTRADOR if o.is_superuser else ROL_ABOGADO,
        ),
    )

    @post_generation
    def password(self: User, create: bool, extracted: str | None, **kwargs):  # noqa: FBT001
        password = (
            extracted
            if extracted
            else Faker(
                "password",
                length=42,
                special_chars=True,
                digits=True,
                upper_case=True,
                lower_case=True,
            ).evaluate(None, None, extra={"locale": None})
        )
        self.set_password(password)
        if create:
            self.save()

    class Meta:
        model = User
        django_get_or_create = ["username"]
        skip_postgeneration_save = True
