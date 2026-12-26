import contextlib
from http import HTTPStatus
from importlib import reload

import pytest
from django.contrib import admin
from django.contrib.auth.models import AnonymousUser
from django.urls import reverse
from pytest_django.asserts import assertRedirects

from foros.users.models import User


class TestUserAdmin:
    def test_changelist(self, admin_client):
        url = reverse("admin:users_user_changelist")
        response = admin_client.get(url)
        assert response.status_code == HTTPStatus.OK

    def test_search(self, admin_client):
        url = reverse("admin:users_user_changelist")
        response = admin_client.get(url, data={"q": "test"})
        assert response.status_code == HTTPStatus.OK

    def test_search_by_username_name_and_email(self, admin_client):
        User.objects.create_user(
            username="abogado_uno",
            name="",
            email="uno@estudio.test",
            password="My_R@ndom-P@ssw0rd",  # noqa: S106
        )
        User.objects.create_user(
            username="abogado_dos",
            name="María López",
            email="dos@estudio.test",
            password="My_R@ndom-P@ssw0rd",  # noqa: S106
        )
        url = reverse("admin:users_user_changelist")

        resp_username = admin_client.get(url, data={"q": "abogado_uno"})
        assert resp_username.status_code == HTTPStatus.OK
        assert b"abogado_uno" in resp_username.content
        assert b"abogado_dos" not in resp_username.content

        resp_email = admin_client.get(url, data={"q": "uno@estudio.test"})
        assert resp_email.status_code == HTTPStatus.OK
        assert b"abogado_uno" in resp_email.content
        assert b"abogado_dos" not in resp_email.content

        resp_name = admin_client.get(url, data={"q": "María López"})
        assert resp_name.status_code == HTTPStatus.OK
        assert b"abogado_dos" in resp_name.content
        assert b"abogado_uno" not in resp_name.content

    def test_add(self, admin_client):
        url = reverse("admin:users_user_add")
        response = admin_client.get(url)
        assert response.status_code == HTTPStatus.OK

        response = admin_client.post(
            url,
            data={
                "username": "test",
                "password1": "My_R@ndom-P@ssw0rd",
                "password2": "My_R@ndom-P@ssw0rd",
            },
        )
        assert response.status_code == HTTPStatus.FOUND
        assert User.objects.filter(username="test").exists()

    def test_view_user(self, admin_client):
        user = User.objects.get(username="admin")
        url = reverse("admin:users_user_change", kwargs={"object_id": user.pk})
        response = admin_client.get(url)
        assert response.status_code == HTTPStatus.OK

    @pytest.fixture
    def _force_allauth(self, settings):
        settings.DJANGO_ADMIN_FORCE_ALLAUTH = True
        # Reload the admin module to apply the setting change
        import foros.users.admin as users_admin  # noqa: PLC0415

        with contextlib.suppress(admin.sites.AlreadyRegistered):  # type: ignore[attr-defined]
            reload(users_admin)

    @pytest.mark.django_db
    @pytest.mark.usefixtures("_force_allauth")
    def test_allauth_login(self, rf, settings):
        request = rf.get("/fake-url")
        request.user = AnonymousUser()
        response = admin.site.login(request)

        # The `admin` login view should redirect to the `allauth` login view
        target_url = reverse(settings.LOGIN_URL) + "?next=" + request.path
        assertRedirects(response, target_url, fetch_redirect_response=False)
