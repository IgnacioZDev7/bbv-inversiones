"""Resumen de la página Pipeline: KPIs, series, errores por etapa e historial."""
from datetime import timedelta

import pytest
from django.contrib.auth.models import Group
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from apps.financials.models import Empresa, ReporteFinanciero, SectorEmpresa
from apps.processing.models import ProcesoCarga
from services.ingestion.pipeline import FinancialPipeline

URL = "/api/pipeline/resumen/"


def _usuario(rol):
    usuario = Usuario.objects.create_user(
        username=f"pipe_{rol.lower()}", email=f"pipe_{rol.lower()}@ejemplo.com", nombre="Ana", apellido_paterno="Pérez",
    )
    usuario.groups.add(Group.objects.get_or_create(name=rol)[0])
    return usuario


def _cliente(usuario):
    cliente = APIClient()
    cliente.force_authenticate(user=usuario)
    return cliente


def _reporte(empresa, gestion, trimestre, estado):
    return ReporteFinanciero.objects.create(
        empresa=empresa, gestion=gestion, trimestre=trimestre, tipo_periodo="TRIMESTRAL",
        url_pdf=f"https://ejemplo.com/{gestion}{trimestre}.pdf", estado_procesamiento=estado, datos_extraidos_json={},
    )


def _ejecucion(empresa, reporte, estado, usuario=None, segundos=12):
    inicio = timezone.now()
    proceso = ProcesoCarga.objects.create(
        empresa=empresa, reporte=reporte, usuario=usuario, tipo_proceso="carga_completa", estado=estado,
        fecha_fin=inicio + timedelta(seconds=segundos),
    )
    ProcesoCarga.objects.filter(pk=proceso.pk).update(fecha_inicio=inicio)
    return proceso


@pytest.fixture
def escenario(db):
    analista = _usuario("Analista")
    sector = SectorEmpresa.objects.create(nombre="Industrial", activo=True)
    empresa = Empresa.objects.create(nombre="Empresa Pipeline", codigo_bbv="PIP", sector=sector)
    ok = _reporte(empresa, 2025, 4, "PROCESADO")
    revision = _reporte(empresa, 2026, 1, "REVISION")
    error = _reporte(empresa, 2026, 2, "ERROR")
    _ejecucion(empresa, ok, "exitoso", analista)
    _ejecucion(empresa, revision, "exitoso", analista)
    _ejecucion(empresa, error, "fallido")
    ProcesoCarga.objects.create(empresa=empresa, reporte=error, tipo_proceso="descarga", estado="fallido")
    return {"analista": analista}


class TestResumenPipeline:
    def test_kpis_cuentan_estados_y_tasa_de_exito(self, escenario):
        kpis = _cliente(escenario["analista"]).get(URL).json()["kpis"]
        assert (kpis["procesados"], kpis["en_revision"], kpis["en_error"]) == (1, 1, 1)
        assert kpis["tasa_exito"] == pytest.approx(66.7)
        assert kpis["ultima_ejecucion"]["empresa"] == "PIP"

    def test_series_por_gestion_separan_revision(self, escenario):
        series = _cliente(escenario["analista"]).get(URL).json()["por_gestion"]
        assert series == [
            {"gestion": 2025, "exitosas": 1, "en_revision": 0, "fallidas": 0, "no_publicado": 0},
            {"gestion": 2026, "exitosas": 0, "en_revision": 1, "fallidas": 1, "no_publicado": 0},
        ]

    def test_fallidas_de_periodos_no_publicados_se_separan(self, escenario):
        from datetime import date
        from unittest import mock

        empresa = Empresa.objects.get(codigo_bbv="PIP")
        _ejecucion(empresa, _reporte(empresa, 2026, 4, "ERROR"), "fallido")
        with mock.patch("services.ingestion.ejecuciones.timezone.localdate", return_value=date(2026, 12, 9)):
            series = _cliente(escenario["analista"]).get(URL).json()["por_gestion"]
        fila_2026 = next(f for f in series if f["gestion"] == 2026)
        # 2026-T2 ya se había publicado (falla real); 2026-T4 todavía no.
        assert (fila_2026["fallidas"], fila_2026["no_publicado"]) == (1, 1)

    def test_errores_por_etapa_usa_la_etapa_que_fallo(self, escenario):
        errores = _cliente(escenario["analista"]).get(URL).json()["errores_por_etapa"]
        assert errores == [{"etapa": "Descarga", "cantidad": 1}]

    def test_historial_trae_usuario_periodo_y_duracion(self, escenario):
        historial = _cliente(escenario["analista"]).get(URL).json()["historial"]
        assert len(historial) == 3
        fila = next(f for f in historial if f["periodo"] == "2026-T1")
        assert fila["usuario"] == "Ana Pérez"
        assert fila["estado_reporte"] == "REVISION"
        assert fila["duracion_segundos"] == pytest.approx(12.0)
        programada = next(f for f in historial if f["periodo"] == "2026-T2")
        assert programada["usuario"] == "Proceso programado"

    @pytest.mark.parametrize("rol, codigo", [("Administrador", 200), ("Inversionista", 403), ("Auditor", 403)])
    def test_permisos_por_rol(self, db, rol, codigo):
        assert _cliente(_usuario(rol)).get(URL).status_code == codigo

    def test_pipeline_registra_al_usuario_que_lo_ejecuta(self, escenario):
        pipeline = FinancialPipeline(usuario=escenario["analista"])
        empresa = Empresa.objects.get(codigo_bbv="PIP")
        proceso = pipeline._crear_proceso(empresa, None, "carga_completa")
        assert proceso.usuario == escenario["analista"]

    def test_pipeline_sin_usuario_queda_como_programado(self, escenario):
        empresa = Empresa.objects.get(codigo_bbv="PIP")
        assert FinancialPipeline()._crear_proceso(empresa, None, "carga_completa").usuario is None
