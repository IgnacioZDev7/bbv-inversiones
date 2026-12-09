"""Hallazgos de la validación contable por empresa (ficha de empresa)."""
import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from apps.financials.models import Empresa, ReporteFinanciero, SectorEmpresa

CUADRADO = {
    "total_activo_corriente": 600.0, "total_activo_no_corriente": 400.0, "total_activo": 1000.0,
    "total_pasivo_corriente": 300.0, "total_pasivo_no_corriente": 100.0, "total_pasivo": 400.0,
    "total_patrimonio": 600.0,
}


def _reporte(empresa, gestion, trimestre, estado="PROCESADO", totales=None):
    return ReporteFinanciero.objects.create(
        empresa=empresa, gestion=gestion, trimestre=trimestre, tipo_periodo="TRIMESTRAL",
        url_pdf=f"https://ejemplo.com/{empresa.pk}{gestion}{trimestre}.pdf", estado_procesamiento=estado,
        datos_extraidos_json=totales if totales is not None else CUADRADO,
    )


@pytest.fixture
def cliente(db):
    usuario = Usuario.objects.create_user(username="hal_emp", email="hal_emp@ejemplo.com")
    cliente = APIClient()
    cliente.force_authenticate(user=usuario)
    return cliente


@pytest.fixture
def empresa(db):
    sector = SectorEmpresa.objects.create(nombre="Industrial", activo=True)
    return Empresa.objects.create(nombre="Alfa", codigo_bbv="ALF", sector=sector)


def _url(empresa):
    return f"/api/empresas/{empresa.pk}/hallazgos/"


def test_hueco_y_variacion_atipica_con_su_reporte(cliente, empresa):
    _reporte(empresa, 2025, 1)
    # Falta 2025-T2: hueco en la serie al llegar a T3.
    t3 = _reporte(empresa, 2025, 3)
    # Activo +100 % respecto de T3: variación atípica.
    t4 = _reporte(empresa, 2025, 4, totales={**CUADRADO, "total_activo": 2000.0, "total_activo_no_corriente": 1400.0,
                                             "total_patrimonio": 1600.0})
    respuesta = cliente.get(_url(empresa))
    assert respuesta.status_code == 200
    por_tipo = {(h["tipo"], h["trimestre"]): h for h in respuesta.json()}
    assert por_tipo[("HUECO_SERIE", 3)]["id_reporte"] == t3.pk
    assert "2025-T2" in por_tipo[("HUECO_SERIE", 3)]["detalle"]
    assert por_tipo[("VARIACION_ATIPICA", 4)]["id_reporte"] == t4.pk


def test_serie_sin_hallazgos_y_otras_empresas_no_se_mezclan(cliente, empresa):
    _reporte(empresa, 2025, 1)
    _reporte(empresa, 2025, 2)
    otra = Empresa.objects.create(nombre="Beta", codigo_bbv="BET", sector=empresa.sector)
    _reporte(otra, 2025, 1, totales={**CUADRADO, "total_activo": 10.0})
    assert cliente.get(_url(empresa)).json() == []


def test_exige_sesion(empresa):
    assert APIClient().get(_url(empresa)).status_code == 401
