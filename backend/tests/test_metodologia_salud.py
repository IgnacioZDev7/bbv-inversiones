"""Metodología del puntaje de salud financiera: pesos expuestos y cálculo coherente."""
import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from apps.analytics.services import (
    calculate_financial_health_score,
    classify_health_score,
    metodologia_salud,
)

URL = "/api/salud-financiera/metodologia/"


def test_pesos_suman_cien():
    pesos = [c["peso"] for c in metodologia_salud()["componentes"]]
    assert pesos == [35, 35, 20, 10]
    assert sum(pesos) == 100


@pytest.mark.parametrize(
    "liq, end, crec, solv, esperado",
    [
        (1.5, 0.4, 0.10, 2.0, 100),   # todos en su valor pleno
        (0.8, 0.9, -0.15, 1.0, 0),    # todos en su valor cero
        (1.15, 0.65, -0.025, 1.5, 50),  # todos a mitad de camino
        (2.0, 0.4, 0, 2.5, 92),       # 35 + 35 + 12 + 10
    ],
)
def test_puntaje_segun_metodologia(liq, end, crec, solv, esperado):
    assert calculate_financial_health_score(liq, end, crec, solv) == esperado


def test_clasificacion_por_umbrales():
    assert classify_health_score(80) == "Excelente"
    assert classify_health_score(79) == "Saludable"
    assert classify_health_score(40) == "Observación"
    assert classify_health_score(39) == "Riesgo"


@pytest.mark.django_db
def test_endpoint_exige_sesion_y_devuelve_metodologia():
    assert APIClient().get(URL).status_code == 401
    usuario = Usuario.objects.create_user(username="met_salud", email="met_salud@ejemplo.com")
    cliente = APIClient()
    cliente.force_authenticate(user=usuario)
    respuesta = cliente.get(URL)
    assert respuesta.status_code == 200
    datos = respuesta.json()
    assert [c["clave"] for c in datos["componentes"]] == ["liquidez", "endeudamiento", "crecimiento", "solvencia"]
    assert datos["umbral_fortaleza"] == 0.8
    assert datos["umbral_vigilar"] == 0.6
