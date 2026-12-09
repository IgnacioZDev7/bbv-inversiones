"""Perfiles de inversión (P0-7): categorías sin lenguaje de compra/venta, aviso
fijo, puntaje que no satura y entidades financieras comparadas solo en su sector."""
import pytest
from django.core.cache import cache
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import Usuario
from apps.analytics.perfiles import AVISO, categoria, es_sector_financiero, perfiles_inversion
from apps.financials.models import Empresa, ReporteFinanciero, SectorEmpresa
from tests.claves_prueba import clave_segura


def _balance(ac, pc, activo, pasivo, patrimonio):
    return {
        "total_activo_corriente": ac, "total_pasivo_corriente": pc,
        "total_activo": activo, "total_pasivo": pasivo, "total_patrimonio": patrimonio,
    }


def _empresa(sector, codigo, balance, previo=None):
    empresa = Empresa.objects.create(nombre=f"Empresa {codigo}", codigo_bbv=codigo, sector=sector)
    if previo:
        ReporteFinanciero.objects.create(
            empresa=empresa, gestion=2026, trimestre=2, url_pdf="https://e.com/a.pdf",
            estado_procesamiento="PROCESADO", datos_extraidos_json=previo,
        )
    ReporteFinanciero.objects.create(
        empresa=empresa, gestion=2026, trimestre=3, url_pdf="https://e.com/b.pdf",
        estado_procesamiento="PROCESADO", datos_extraidos_json=balance,
    )
    return empresa


@pytest.fixture(autouse=True)
def _sin_cache():
    cache.clear()
    yield
    cache.clear()


def test_categorias_informativas():
    assert [categoria(p) for p in (95, 70, 50, 25, 5)] == [
        "Perfil sólido", "Favorable", "Neutral", "Precaución", "Riesgo alto",
    ]


def test_detecta_sectores_financieros():
    assert es_sector_financiero("Bancos")
    assert es_sector_financiero("Sociedad de Titularización")
    assert es_sector_financiero("Cooperativas")
    assert not es_sector_financiero("Industrial")


@pytest.mark.django_db
def test_empresas_sanas_no_saturan_en_100_cuando_tienen_pares():
    sector = SectorEmpresa.objects.create(nombre="Industrial")
    # Las cuatro superan todos los umbrales (puntaje base 100), con ratios distintos.
    for i, codigo in enumerate(["AAA", "BBB", "CCC", "DDD"]):
        _empresa(sector, codigo, _balance(300 + 50 * i, 100, 1000, 300 - 20 * i, 700 + 20 * i),
                 previo=_balance(300, 100, 1000, 300, 600))
    perfiles = perfiles_inversion()["perfiles"]
    assert all(p["puntaje_base"] == 100 for p in perfiles)
    puntajes = sorted(p["puntaje"] for p in perfiles)
    assert len(set(puntajes)) == 4  # discrimina
    assert puntajes[0] < 100


@pytest.mark.django_db
def test_entidad_financiera_se_compara_solo_contra_su_sector():
    bancos = SectorEmpresa.objects.create(nombre="Bancos")
    industrial = SectorEmpresa.objects.create(nombre="Industrial")
    for codigo, pasivo in [("BA1", 900), ("BA2", 920), ("BA3", 880)]:
        _empresa(bancos, codigo, _balance(None, None, 1000, pasivo, 1000 - pasivo))
    _empresa(industrial, "IND", _balance(300, 100, 1000, 300, 700))

    perfiles = {p["codigo_bbv"]: p for p in perfiles_inversion()["perfiles"]}
    assert perfiles["BA3"]["financiera"] is True
    assert perfiles["BA3"]["pares_sector"] == 2  # solo bancos
    # Menos endeudado de su sector: mejor que los otros bancos, sin importar a la industrial.
    assert perfiles["BA3"]["puntaje"] > perfiles["BA2"]["puntaje"]
    assert perfiles["BA3"]["puntaje"] == perfiles["BA3"]["percentil_sector"]


@pytest.mark.django_db
def test_sin_pares_usa_el_puntaje_base_y_lo_avisa():
    sector = SectorEmpresa.objects.create(nombre="Construcción")
    _empresa(sector, "SOL", _balance(300, 100, 1000, 300, 700))
    perfil = perfiles_inversion()["perfiles"][0]
    assert perfil["percentil_sector"] is None
    assert perfil["puntaje"] == perfil["puntaje_base"]
    assert "Sin pares" in perfil["comparacion"]


@pytest.mark.django_db
def test_endpoint_devuelve_aviso_y_categorias():
    usuario = Usuario.objects.create_user(
        username="inv_perfiles", email="inv_perfiles@example.com", password=clave_segura(), nombre="I"
    )
    cliente = APIClient()
    cliente.credentials(HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(usuario).access_token}")
    respuesta = cliente.get("/api/perfiles-inversion/")
    assert respuesta.status_code == 200
    assert respuesta.json()["aviso"] == AVISO
    assert "Compra" not in " ".join(respuesta.json()["categorias"])
