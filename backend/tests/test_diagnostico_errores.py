"""Reintento de periodos fallidos y diagnóstico por HEAD de los reportes en ERROR (ítem 7c)."""
from datetime import date

import pytest
import requests
from django.contrib.auth.models import Group
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from apps.financials.models import Empresa, ReporteFinanciero, SectorEmpresa
from services.ingestion import diagnostico_errores, ejecuciones

HOY = date(2026, 12, 9)
NO_PUBLICADO = ReporteFinanciero.DiagnosticoError.NO_PUBLICADO_BBV
REINTENTABLE = ReporteFinanciero.DiagnosticoError.REINTENTABLE


@pytest.fixture
def empresa(db):
    sector = SectorEmpresa.objects.create(nombre="Industrial", activo=True)
    return Empresa.objects.create(nombre="Sofía", codigo_bbv="SOF", sector=sector)


@pytest.fixture
def cliente(db):
    usuario = Usuario.objects.create_user(username="diag_analista", email="diag_analista@ejemplo.com")
    usuario.groups.add(Group.objects.get_or_create(name="Analista")[0])
    cliente = APIClient()
    cliente.force_authenticate(user=usuario)
    return cliente


@pytest.fixture(autouse=True)
def sin_hilos(monkeypatch):
    monkeypatch.setattr(ejecuciones, "lanzar_en_hilo", lambda *a, **k: None)
    original = ejecuciones.periodo_publicado
    monkeypatch.setattr(ejecuciones, "periodo_publicado", lambda g, t, hoy=None: original(g, t, HOY))


def _reporte(empresa, gestion, trimestre, estado="ERROR"):
    return ReporteFinanciero.objects.create(
        empresa=empresa, gestion=gestion, trimestre=trimestre, tipo_periodo="TRIMESTRAL",
        url_pdf=f"https://ejemplo.com/{gestion}{trimestre}.pdf", estado_procesamiento=estado,
        datos_extraidos_json={},
    )


class Respuesta:
    def __init__(self, status_code):
        self.status_code = status_code


class SesionFalsa:
    """Responde a cada HEAD según una función (url -> código o excepción)."""

    def __init__(self, responder):
        self.responder = responder
        self.urls = []

    def head(self, url, **kwargs):
        self.urls.append(url)
        resultado = self.responder(url)
        if isinstance(resultado, Exception):
            raise resultado
        return Respuesta(resultado)


def test_un_periodo_fallido_se_puede_seleccionar_y_reintentar(cliente, empresa):
    _reporte(empresa, 2022, 1)
    grilla = {(p["gestion"], p["trimestre"]): p for p in ejecuciones.grilla_periodos(empresa, 2022, 2022, HOY)}
    assert grilla[(2022, 1)]["estado"] == "error"

    respuesta = cliente.post("/api/pipeline/ejecuciones/", {
        "empresa": empresa.pk, "periodos": [{"gestion": 2022, "trimestre": 1}],
    }, format="json")
    assert respuesta.status_code == 201, respuesta.json()
    assert [(p["gestion"], p["trimestre"]) for p in respuesta.json()["periodos"]] == [(2022, 1)]
    assert respuesta.json()["omitidos"] == []


def test_clasificacion_por_head(empresa):
    no_publicado = _reporte(empresa, 2022, 1)
    reintentable = _reporte(empresa, 2022, 2)
    sin_respuesta = _reporte(empresa, 2022, 3)
    procesado = _reporte(empresa, 2022, 4, estado="PROCESADO")

    intentos_t2 = []

    def responder(url):
        if "Trimestre 1/" in url:
            return 404
        if "Trimestre 2/" in url:
            # El primer patrón de nombre no existe; el siguiente sí: el PDF está publicado.
            intentos_t2.append(url)
            return 404 if len(intentos_t2) == 1 else 200
        return requests.Timeout("sin respuesta")

    sesion = SesionFalsa(responder)

    conteos = diagnostico_errores.diagnosticar_reportes(sesion=sesion)

    assert conteos == {"NO_PUBLICADO_BBV": 1, "REINTENTABLE": 1, "SIN_CLASIFICAR": 1}
    for reporte in (no_publicado, reintentable, sin_respuesta, procesado):
        reporte.refresh_from_db()
    assert no_publicado.diagnostico_error == NO_PUBLICADO
    assert reintentable.diagnostico_error == REINTENTABLE
    assert sin_respuesta.diagnostico_error is None
    assert procesado.diagnostico_error is None
    # El diagnóstico no cambia el estado: siguen en ERROR.
    assert {r.estado_procesamiento for r in (no_publicado, reintentable, sin_respuesta)} == {"ERROR"}
    # Solo se consulta a la BBV por los reportes en ERROR.
    assert not any("Trimestre 4/" in url for url in sesion.urls)


def test_un_error_5xx_no_clasifica_como_no_publicado(empresa):
    reporte = _reporte(empresa, 2022, 1)
    conteos = diagnostico_errores.diagnosticar_reportes(sesion=SesionFalsa(lambda url: 503))
    assert conteos["SIN_CLASIFICAR"] == 1
    reporte.refresh_from_db()
    assert reporte.diagnostico_error is None


def test_kpis_cuentan_aparte_los_no_publicados_por_la_bbv(cliente, empresa):
    _reporte(empresa, 2022, 1)
    _reporte(empresa, 2022, 2)
    ReporteFinanciero.objects.filter(trimestre=1).update(diagnostico_error=NO_PUBLICADO)

    kpis = cliente.get("/api/pipeline/resumen/").json()["kpis"]
    assert (kpis["en_error"], kpis["no_publicado_bbv"]) == (1, 1)

    grilla = {(p["gestion"], p["trimestre"]): p for p in ejecuciones.grilla_periodos(empresa, 2022, 2022, HOY)}
    assert grilla[(2022, 1)]["diagnostico_error"] == "NO_PUBLICADO_BBV"
    assert grilla[(2022, 2)]["diagnostico_error"] is None
