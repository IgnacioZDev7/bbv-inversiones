"""Retiro del simulador SVM.

El simulador lo reemplaza la Proyección financiera (/api/proyeccion/). Sus
rutas dejan de existir (404), las simulaciones guardadas se conservan y
ninguna ruta en ejecución invoca el modelo SVM.
"""
import pytest
from django.conf import settings
from django.contrib.auth.models import Group
from django.urls import NoReverseMatch, Resolver404, resolve, reverse
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from apps.analytics.models import SimulacionFinanciera

RUTAS_RETIRADAS = ("/api/simulator/", "/api/simulator/execute/", "/api/simulator/1/")


@pytest.fixture
def inversionista(db):
    usuario = Usuario.objects.create_user(
        username="inversionista_sim", email="inversionista_sim@example.com", password=None,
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
@pytest.mark.parametrize("metodo, ruta", [
    ("get", "/api/simulator/"),
    ("post", "/api/simulator/"),
    ("post", "/api/simulator/execute/"),
    ("get", "/api/simulator/1/"),
    ("patch", "/api/simulator/1/"),
    ("delete", "/api/simulator/1/"),
])
def test_endpoints_del_simulador_devuelven_404(metodo, ruta, inversionista):
    respuesta = getattr(_cliente(inversionista), metodo)(
        ruta, {"empresa_id": 1, "monto": 1000, "horizonte": 5}, format="json"
    )
    assert respuesta.status_code == 404


@pytest.mark.django_db
def test_simulador_sin_sesion_tambien_devuelve_404():
    assert _cliente().post("/api/simulator/execute/", {}, format="json").status_code == 404


@pytest.mark.parametrize("ruta", RUTAS_RETIRADAS)
def test_rutas_del_simulador_no_se_resuelven(ruta):
    with pytest.raises(Resolver404):
        resolve(ruta)


@pytest.mark.parametrize("nombre", ["simulacion-list", "simulacion-execute"])
def test_nombres_de_ruta_del_simulador_no_existen(nombre):
    with pytest.raises(NoReverseMatch):
        reverse(nombre)


def test_alcance_de_limite_del_simulador_retirado():
    assert "simulacion" not in settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]


@pytest.mark.django_db
def test_simulaciones_guardadas_se_conservan(inversionista):
    SimulacionFinanciera.objects.create(
        usuario=inversionista, nombre_simulacion="Histórica",
        parametros={"monto": 1000}, resultado={"svm_prediction": None},
    )
    assert SimulacionFinanciera.objects.filter(usuario=inversionista).count() == 1


def test_los_servicios_de_analisis_no_invocan_el_svm():
    import apps.analytics.services as servicios

    assert not hasattr(servicios, "predict_financial_health")
    assert not hasattr(servicios, "SimulationService")
