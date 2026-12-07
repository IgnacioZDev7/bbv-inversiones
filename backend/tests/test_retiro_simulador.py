"""Retiro del simulador SVM.

El simulador lo reemplaza la Proyección financiera (/api/proyeccion/). Sus
rutas dejan de existir (404), las simulaciones guardadas se conservan y el
código del SVM (servicio, modelos .pkl, permiso CanSimulate y comando del
dataset de entrenamiento) ya no forma parte del sistema.
"""
import importlib
from pathlib import Path

import pytest
from django.conf import settings
from django.contrib.auth.models import Group
from django.core.management import CommandError, call_command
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


def test_el_servicio_svm_ya_no_se_puede_importar():
    with pytest.raises(ModuleNotFoundError):
        importlib.import_module("apps.analytics.svm_service")


def test_el_permiso_de_simulacion_ya_no_existe():
    import core.permissions as permisos

    assert not hasattr(permisos, "CanSimulate")


def test_los_modelos_del_svm_ya_no_estan_en_disco():
    directorio = Path(settings.BASE_DIR) / "ml_models"
    assert not (directorio / "financial_health_svm.pkl").exists()
    assert not (directorio / "financial_health_scaler.pkl").exists()
    assert list(directorio.glob("*.pkl")) == []


def test_el_comando_del_dataset_del_svm_ya_no_existe():
    with pytest.raises(CommandError):
        call_command("build_financial_dataset")
