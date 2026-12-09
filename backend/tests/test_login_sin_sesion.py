"""Con frontend y API en el mismo origen, la cookie sessionid que deja el login
hacía que DRF exigiera CSRF: un nuevo login con esa cookie viva respondía 403 y el usuario no podía volver a entrar."""
import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from tests.claves_prueba import clave_segura

CLAVE = clave_segura()


@pytest.mark.django_db
def test_nuevo_login_con_cookie_de_sesion_viva_no_exige_csrf():
    Usuario.objects.create_user(username="sin_sesion", email="sin_sesion@example.com", password=CLAVE, nombre="S")
    cliente = APIClient(enforce_csrf_checks=True)
    datos = {"email": "sin_sesion@example.com", "password": CLAVE}

    assert cliente.post("/api/auth/login/", datos, format="json").status_code == 200
    assert "sessionid" in cliente.cookies  # la sesión de Django sigue abriéndose (bitácora)

    assert cliente.post("/api/auth/login/", datos, format="json").status_code == 200
