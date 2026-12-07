"""Retiro de la verificación biométrica.

La biometría facial (AWS Rekognition) se retiró del sistema; el código queda
conservado en el tag v1-pre-defensa. Sus rutas dejan de existir (404) y no
quedan restos de su configuración: ni el alcance de límite 'biometria', ni la
app 'apps.biometrics', ni las variables de AWS.
"""
import pytest
from django.conf import settings
from django.contrib.auth.models import Group
from django.urls import NoReverseMatch, Resolver404, resolve, reverse
from rest_framework.test import APIClient

from apps.accounts.models import Usuario

RUTAS_RETIRADAS = (
    "/api/biometrics/verify/",
    "/api/biometrics/liveness/",
    "/api/biometrics/verify-poses/",
    "/api/biometrics/validate-document/",
)


@pytest.fixture
def inversionista(db):
    usuario = Usuario.objects.create_user(
        username="inversionista_bio", email="inversionista_bio@example.com", password=None,
        nombre="Inversionista",
    )
    usuario.groups.set([Group.objects.get_or_create(name="Inversionista")[0]])
    return usuario


def _cliente(usuario=None):
    cliente = APIClient()
    if usuario is not None:
        cliente.force_authenticate(user=usuario)
    return cliente


@pytest.mark.django_db
@pytest.mark.parametrize("ruta", RUTAS_RETIRADAS)
def test_endpoints_de_biometria_devuelven_404(ruta, inversionista):
    respuesta = _cliente(inversionista).post(ruta, {}, format="multipart")
    assert respuesta.status_code == 404


@pytest.mark.django_db
@pytest.mark.parametrize("ruta", RUTAS_RETIRADAS)
def test_endpoints_de_biometria_sin_sesion_tambien_devuelven_404(ruta):
    assert _cliente().post(ruta, {}, format="multipart").status_code == 404


@pytest.mark.parametrize("ruta", RUTAS_RETIRADAS)
def test_rutas_de_biometria_no_se_resuelven(ruta):
    with pytest.raises(Resolver404):
        resolve(ruta)


@pytest.mark.parametrize("nombre", [
    "biometrics-verify",
    "biometrics-liveness",
    "biometrics-validate-document",
    "biometrics-verify-poses",
])
def test_nombres_de_ruta_de_biometria_no_existen(nombre):
    with pytest.raises(NoReverseMatch):
        reverse(nombre)


def test_alcance_de_limite_biometria_no_existe():
    assert "biometria" not in settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]


def test_app_de_biometria_no_esta_instalada():
    assert "apps.biometrics" not in settings.INSTALLED_APPS


def test_settings_no_tiene_bucket_de_s3():
    assert not hasattr(settings, "AWS_S3_BUCKET_NAME")


@pytest.mark.parametrize("variable", [
    "AWS_ACCESS_KEY_ID",
    "AWS_SECRET_ACCESS_KEY",
    "AWS_DEFAULT_REGION",
])
def test_settings_no_tiene_credenciales_de_aws(variable):
    assert not hasattr(settings, variable)
