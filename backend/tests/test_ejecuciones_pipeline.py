"""Ejecuciones del pipeline en segundo plano: regla de publicación, cancelación y aprobación por regla."""
import time
from datetime import date

import pytest
from django.contrib.auth.models import Group
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from apps.audit.models import BitacoraSistema
from apps.financials.models import Empresa, ReporteFinanciero, SectorEmpresa
from apps.processing.models import EjecucionPipeline
from services.ingestion import ejecuciones
from services.ingestion.pipeline import EjecucionCancelada

HOY = date(2026, 12, 9)
CUADRADO = {
    "total_activo_corriente": 600.0, "total_activo_no_corriente": 400.0, "total_activo": 1000.0,
    "total_pasivo_corriente": 300.0, "total_pasivo_no_corriente": 100.0, "total_pasivo": 400.0,
    "total_patrimonio": 600.0,
}


@pytest.fixture
def empresa(db):
    sector = SectorEmpresa.objects.create(nombre="Industrial", activo=True)
    return Empresa.objects.create(nombre="Alfa", codigo_bbv="ALF", sector=sector)


@pytest.fixture
def analista(db):
    usuario = Usuario.objects.create_user(username="pipe_analista", email="pipe_analista@ejemplo.com")
    usuario.groups.add(Group.objects.get_or_create(name="Analista")[0])
    return usuario


@pytest.fixture
def cliente(analista):
    cliente = APIClient()
    cliente.force_authenticate(user=analista)
    return cliente


@pytest.fixture(autouse=True)
def sin_hilos(monkeypatch):
    lanzadas = []
    monkeypatch.setattr(ejecuciones, "lanzar_en_hilo", lanzadas.append)
    return lanzadas


@pytest.fixture(autouse=True)
def hoy_fijo(monkeypatch):
    original = ejecuciones.periodo_publicado
    monkeypatch.setattr(ejecuciones, "periodo_publicado", lambda g, t, hoy=None: original(g, t, HOY))


def _reporte(empresa, gestion, trimestre, estado="PROCESADO", totales=None):
    return ReporteFinanciero.objects.create(
        empresa=empresa, gestion=gestion, trimestre=trimestre, tipo_periodo="TRIMESTRAL",
        url_pdf=f"https://ejemplo.com/{gestion}{trimestre}.pdf", estado_procesamiento=estado,
        datos_extraidos_json=totales if totales is not None else CUADRADO,
    )


class PipelineFalso:
    """Simula el pipeline: crea el reporte PROCESADO con los totales indicados."""

    def __init__(self, usuario=None, totales=None, al_procesar=None):
        self.llamadas = []
        self.totales = totales or {}
        self.al_procesar = al_procesar
        self.reporte_creado = False
        self.reporte_actual = None

    def __call__(self, usuario=None):
        return self

    def procesar_reporte(self, empresa, gestion, trimestre, observador=None):
        self.llamadas.append((gestion, trimestre))
        if self.al_procesar:
            self.al_procesar(len(self.llamadas))
        for etapa in ("descarga", "extraccion", "limpieza", "validacion"):
            if observador.cancelado():
                raise EjecucionCancelada()
            observador.iniciar(etapa)
            observador.terminar(etapa)
        _reporte(empresa, gestion, trimestre, totales=self.totales.get((gestion, trimestre), CUADRADO))
        return {"success": True}


def test_regla_de_publicacion():
    assert ejecuciones.periodo_publicado(2026, 3, HOY) is True
    assert ejecuciones.periodo_publicado(2026, 4, HOY) is False


def test_grilla_marca_no_publicados_y_procesados(empresa):
    _reporte(empresa, 2026, 1)
    _reporte(empresa, 2026, 2, estado="REVISION")
    grilla = {(p["gestion"], p["trimestre"]): p["estado"] for p in ejecuciones.grilla_periodos(empresa, 2026, 2026, HOY)}
    assert grilla == {
        (2026, 1): "procesado", (2026, 2): "revision", (2026, 3): "disponible", (2026, 4): "no_publicado",
    }


def test_iniciar_omite_no_publicados_y_procesados(cliente, empresa, sin_hilos):
    _reporte(empresa, 2026, 1)
    respuesta = cliente.post("/api/pipeline/ejecuciones/", {
        "empresa": empresa.pk,
        "periodos": [{"gestion": 2026, "trimestre": t} for t in (1, 2, 3, 4)],
    }, format="json")
    assert respuesta.status_code == 201, respuesta.json()
    datos = respuesta.json()
    assert [(p["gestion"], p["trimestre"]) for p in datos["periodos"]] == [(2026, 2), (2026, 3)]
    assert {o["motivo"] for o in datos["omitidos"]} == {"Ya procesado", "No publicado aún"}
    assert datos["estado"] == "EN_CURSO"


def test_sin_periodos_validos_es_400_y_otra_en_curso_es_409(cliente, empresa):
    url = "/api/pipeline/ejecuciones/"
    solo_t4 = {"empresa": empresa.pk, "periodos": [{"gestion": 2026, "trimestre": 4}]}
    assert cliente.post(url, solo_t4, format="json").status_code == 400
    t3 = {"empresa": empresa.pk, "periodos": [{"gestion": 2026, "trimestre": 3}]}
    assert cliente.post(url, t3, format="json").status_code == 201
    assert cliente.post(url, t3, format="json").status_code == 409


def test_cancelar_es_inmediato_y_no_procesa_nada_mas(cliente, empresa):
    creada = cliente.post("/api/pipeline/ejecuciones/", {
        "empresa": empresa.pk, "periodos": [{"gestion": 2025, "trimestre": t} for t in (1, 2, 3, 4)],
    }, format="json").json()
    inicio = time.monotonic()
    respuesta = cliente.post(f"/api/pipeline/ejecuciones/{creada['id_ejecucion']}/cancelar/")
    assert time.monotonic() - inicio < 2
    assert respuesta.json()["estado"] == "CANCELADO"

    pipeline = PipelineFalso()
    ejecuciones.ejecutar(creada["id_ejecucion"], crear_pipeline=pipeline)
    assert pipeline.llamadas == []
    ejecucion = EjecucionPipeline.objects.get(pk=creada["id_ejecucion"])
    assert ejecucion.estado == "CANCELADO"
    assert {p["estado"] for p in ejecucion.periodos} == {"cancelado"}
    assert not ReporteFinanciero.objects.filter(empresa=empresa).exists()


def test_cancelar_a_mitad_corta_entre_etapas(empresa, analista):
    ejecucion, _ = ejecuciones.iniciar_ejecucion(
        empresa, [{"gestion": 2025, "trimestre": t} for t in (1, 2, 3)], usuario=analista, hoy=HOY
    )
    # Al empezar el segundo periodo, el usuario cancela.
    pipeline = PipelineFalso(al_procesar=lambda n: n == 2 and ejecuciones.cancelar_ejecucion(ejecucion))
    ejecuciones.ejecutar(ejecucion.pk, crear_pipeline=pipeline)

    ejecucion.refresh_from_db()
    assert ejecucion.estado == "CANCELADO"
    assert pipeline.llamadas == [(2025, 1), (2025, 2)]
    assert [p["estado"] for p in ejecucion.periodos] == ["procesado", "cancelado", "cancelado"]
    assert ReporteFinanciero.objects.filter(empresa=empresa).count() == 1


def test_aprobacion_automatica_solo_si_cuadra_y_sin_hallazgos(empresa, analista):
    # 2025-T2 duplica el activo respecto de T1: variación atípica → verificar.
    atipico = {**CUADRADO, "total_activo": 2000.0, "total_activo_no_corriente": 1400.0, "total_patrimonio": 1600.0}
    ejecucion, _ = ejecuciones.iniciar_ejecucion(
        empresa, [{"gestion": 2025, "trimestre": 1}, {"gestion": 2025, "trimestre": 2}], usuario=analista, hoy=HOY
    )
    ejecuciones.ejecutar(ejecucion.pk, crear_pipeline=PipelineFalso(totales={(2025, 2): atipico}))

    ejecucion.refresh_from_db()
    assert ejecucion.estado == "COMPLETADO"
    t1, t2 = ejecucion.periodos
    assert (t1["estado"], t1["aprobado_por_regla"]) == ("procesado", True)
    assert (t2["estado"], t2["aprobado_por_regla"]) == ("verificar", False)
    assert t2["hallazgos"] >= 1
    aprobaciones = BitacoraSistema.objects.filter(accion="REVISION", descripcion__startswith="Aprobado por regla")
    assert [a.id_registro for a in aprobaciones] == [str(t1["id_reporte"])]
    assert all(e["estado"] == "procesado" and e["duracion_ms"] is not None for e in t1["etapas"])


def test_solo_admin_y_analista(empresa):
    inversor = Usuario.objects.create_user(username="pipe_inv", email="pipe_inv@ejemplo.com")
    inversor.groups.add(Group.objects.get_or_create(name="Inversionista")[0])
    cliente = APIClient()
    cliente.force_authenticate(user=inversor)
    assert cliente.get(f"/api/pipeline/periodos/?empresa={empresa.pk}").status_code == 403
    assert cliente.post("/api/pipeline/ejecuciones/", {}, format="json").status_code == 403
