from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from django.core.cache import cache

from foros.users.tests.factories import UserFactory

if TYPE_CHECKING:
    from foros.users.models import User


@pytest.fixture(autouse=True)
def _limpiar_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture(autouse=True)
def _media_storage(settings, tmpdir) -> None:
    settings.MEDIA_ROOT = tmpdir.strpath


@pytest.fixture
def user(db) -> User:
    return UserFactory.create()
