"""Pruebas de integración del pipeline de ingesta, del recálculo de indicadores
y del comando reparsear_reportes, usando el PDF real de DIN 2026-T3."""
import shutil
from decimal import Decimal
from io import StringIO
from pathlib import Path

import pytest
from django.contrib.auth.models import Group
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError, transaction
from rest_framework.test import APIClient

from apps.accounts.models import Usuario
from apps.analytics.models import IndicadorFinanciero, ValorIndicador
from apps.analytics.services import AnalysisEngine
from apps.financials.models import CuentaReporte, Empresa, ReporteFinanciero, SectorEmpresa
from services.analytics.codigos_indicadores import CATALOGO_INDICADORES
from services.ingestion.pipeline import FinancialPipeline
from tests.claves_prueba import clave_segura

RUTA_FIXTURE = Path(__file__).parent / "fixtures" / "BG_DIN_2_30SEP2026.pdf"

CODIGOS_TOTALES = {
    "TOTAL_ACTIVO_CORRIENTE",
    "TOTAL_ACTIVO_NO_CORRIENTE",
    "TOTAL_ACTIVO",
    "TOTAL_PASIVO_CORRIENTE",
    "TOTAL_PASIVO_NO_CORRIENTE",
    "TOTAL_PASIVO",
    "TOTAL_PATRIMONIO",
}


@pytest.fixture
def pdf_din(tmp_path):
    destino = tmp_path / "BG_DIN_2_30SEP2026.pdf"
    shutil.copy(RUTA_FIXTURE, destino)
    return destino


@pytest.fixture
def empresa(db):
    sector = SectorEmpresa.objects.create(nombre="Farmacéutico")
    return Empresa.objects.create(nombre="Droguería INTI S.A.", codigo_bbv="DIN", sector=sector)


@pytest.fixture
def pipeline(pdf_din):
    instancia = FinancialPipeline()

    def descarga_simulada(codigo_bbv, gestion, trimestre):
        return {
            "success": True,
            "url": "https://www.bbv.com.bo/EEFF2/DIN/BG_DIN_2_30SEP2026.pdf",
            "ruta_archivo_local": str(pdf_din),
            "nombre_archivo": pdf_din.name,
            "hash_archivo": "hash-de-prueba",
            "tamano_bytes": pdf_din.stat().st_size,
            "patron_exitoso": pdf_din.name,
        }

    instancia.downloader.download_report = descarga_simulada
    return instancia


def codigos_de_indicadores(reporte):
    return set(
        ValorIndicador.objects.filter(indicador__reporte=reporte)
        .values_list("catalogo_indicador__codigo", flat=True)
    )


@pytest.mark.django_db
class TestPipelineIngesta:
    def test_procesa_y_guarda_cuentas_totales_unidad_e_indicadores(self, pipeline, empresa):
        resultado = pipeline.procesar_reporte(empresa, 2026, 3)

        assert resultado["success"] is True, resultado
        reporte = ReporteFinanciero.objects.get(empresa=empresa, gestion=2026, trimestre=3)
        assert reporte.estado_procesamiento == "PROCESADO"
        assert reporte.unidad == "MILES_BS"
        assert str(reporte.fecha_publicacion) == "2026-09-30"
        assert reporte.cuentas.count() == 27
        assert reporte.cuentas.get(codigo="1100000").valor == Decimal("-12457.96")
        assert reporte.datos_extraidos_json["total_activo"] == 1639046.67
        assert reporte.datos_extraidos_json["total_pasivo"] == 711118.42
        assert reporte.datos_extraidos_json["total_patrimonio"] == 927928.24
        assert codigos_de_indicadores(reporte) >= CODIGOS_TOTALES | {"LIQUIDEZ_CORRIENTE", "ENDEUDAMIENTO"}

    def test_activo_negativo_queda_observado_sin_error(self, pipeline, empresa):
        pipeline.procesar_reporte(empresa, 2026, 3)
        reporte = ReporteFinanciero.objects.get(empresa=empresa, gestion=2026, trimestre=3)
        observaciones = reporte.datos_extraidos_json["observaciones"]
        assert reporte.estado_procesamiento == "PROCESADO"
        assert any("1100000" in obs for obs in observaciones)

    def test_es_idempotente(self, pipeline, empresa):
        pipeline.procesar_reporte(empresa, 2026, 3)
        pipeline.procesar_reporte(empresa, 2026, 3)
        reporte = ReporteFinanciero.objects.get(empresa=empresa, gestion=2026, trimestre=3)
        assert reporte.cuentas.count() == 27
        assert ValorIndicador.objects.filter(
            indicador__reporte=reporte, catalogo_indicador__codigo="TOTAL_ACTIVO"
        ).count() == 1

    def test_rechaza_pdf_de_otro_periodo(self, pipeline, empresa):
        resultado = pipeline.procesar_reporte(empresa, 2021, 1)

        assert resultado["success"] is False
        assert resultado["rechazado_por_fecha"] is True
        reporte = ReporteFinanciero.objects.get(empresa=empresa, gestion=2021, trimestre=1)
        assert reporte.estado_procesamiento == "ERROR"
        assert "2026-09-30" in reporte.mensaje_error
        assert "2021" in reporte.mensaje_error
        assert reporte.cuentas.count() == 0
        assert not ValorIndicador.objects.filter(indicador__reporte=reporte).exists()
        assert reporte.datos_extraidos_json is None

    def test_rechazo_limpia_datos_de_un_procesamiento_anterior(self, pipeline, empresa):
        reporte = ReporteFinanciero.objects.create(
            empresa=empresa, gestion=2021, trimestre=1, tipo_periodo="TRIMESTRAL",
            estado_procesamiento="PROCESADO", datos_extraidos_json={"total_activo": 1.0},
        )
        CuentaReporte.objects.create(reporte=reporte, codigo="11100", nombre="Disponibilidades", valor=1)
        AnalysisEngine().process_report(reporte.id_reporte)

        pipeline.procesar_reporte(empresa, 2021, 1)

        reporte.refresh_from_db()
        assert reporte.estado_procesamiento == "ERROR"
        assert reporte.cuentas.count() == 0
        assert not IndicadorFinanciero.objects.filter(reporte=reporte).exists()


@pytest.mark.django_db
class TestModelos:
    def test_reporte_unico_por_empresa_gestion_y_trimestre(self, empresa):
        ReporteFinanciero.objects.create(empresa=empresa, gestion=2026, trimestre=3, tipo_periodo="TRIMESTRAL")
        with pytest.raises(IntegrityError), transaction.atomic():
            ReporteFinanciero.objects.create(empresa=empresa, gestion=2026, trimestre=3, tipo_periodo="TRIMESTRAL")

    def test_cuenta_unica_por_reporte_y_codigo(self, empresa):
        reporte = ReporteFinanciero.objects.create(empresa=empresa, gestion=2026, trimestre=3, tipo_periodo="TRIMESTRAL")
        CuentaReporte.objects.create(reporte=reporte, codigo="1010000", nombre="Disponibilidades", valor=1)
        with pytest.raises(IntegrityError), transaction.atomic():
            CuentaReporte.objects.create(reporte=reporte, codigo="1010000", nombre="Disponibilidades", valor=2)


@pytest.mark.django_db
class TestRecalcularIndicadores:
    @pytest.fixture
    def cliente(self, db):
        usuario = Usuario.objects.create_user(
            username="analista", email="analista@example.com", password=clave_segura(), nombre="Ana"
        )
        # Recalcular es del Administrador y el Analista (matriz de permisos).
        usuario.groups.set([Group.objects.get_or_create(name="Analista")[0]])
        cliente = APIClient()
        cliente.force_authenticate(user=usuario)
        return cliente

    def test_recalcular_conserva_totales_y_cuentas(self, pipeline, empresa, cliente):
        pipeline.procesar_reporte(empresa, 2026, 3)
        reporte = ReporteFinanciero.objects.get(empresa=empresa, gestion=2026, trimestre=3)
        valor_antes = ValorIndicador.objects.get(
            indicador__reporte=reporte, catalogo_indicador__codigo="TOTAL_ACTIVO"
        ).valor

        respuesta = cliente.post(f"/api/indicadores/recalcular/?empresa={empresa.id_empresa}")

        assert respuesta.status_code == 200
        codigos = codigos_de_indicadores(reporte)
        assert CODIGOS_TOTALES <= codigos
        assert ValorIndicador.objects.get(
            indicador__reporte=reporte, catalogo_indicador__codigo="TOTAL_ACTIVO"
        ).valor == valor_antes
        assert reporte.cuentas.count() == 27

    def test_recalcular_usa_los_mismos_codigos_que_el_pipeline(self, pipeline, empresa):
        pipeline.procesar_reporte(empresa, 2026, 3)
        reporte = ReporteFinanciero.objects.get(empresa=empresa, gestion=2026, trimestre=3)
        codigos_pipeline = codigos_de_indicadores(reporte)

        AnalysisEngine().process_report(reporte.id_reporte)

        assert codigos_de_indicadores(reporte) == codigos_pipeline
        assert codigos_pipeline <= set(CATALOGO_INDICADORES)
        assert not codigos_pipeline & {"LIQ_CORR", "END", "CAP_TRAB", "PAT"}

    def test_recalcular_elimina_codigos_obsoletos(self, pipeline, empresa):
        from apps.analytics.models import CatalogoIndicador

        pipeline.procesar_reporte(empresa, 2026, 3)
        reporte = ReporteFinanciero.objects.get(empresa=empresa, gestion=2026, trimestre=3)
        indicador = IndicadorFinanciero.objects.get(reporte=reporte)
        obsoleto = CatalogoIndicador.objects.create(codigo="LIQ_CORR", nombre="Liquidez Corriente")
        ValorIndicador.objects.create(indicador=indicador, catalogo_indicador=obsoleto, valor=1)

        AnalysisEngine().process_report(reporte.id_reporte)

        assert "LIQ_CORR" not in codigos_de_indicadores(reporte)


@pytest.mark.django_db
class TestReparsearReportes:
    def crear_reporte(self, empresa, gestion, trimestre, ruta, **extra):
        return ReporteFinanciero.objects.create(
            empresa=empresa, gestion=gestion, trimestre=trimestre, tipo_periodo="TRIMESTRAL",
            estado_procesamiento=extra.pop("estado", "PROCESADO"), ruta_archivo=str(ruta),
            datos_extraidos_json=extra.pop("datos", {"total_activo": 1.0}), **extra,
        )

    def ejecutar(self, *args):
        salida = StringIO()
        call_command("reparsear_reportes", *args, stdout=salida, stderr=StringIO())
        return salida.getvalue()

    def test_reprocesa_desde_disco(self, empresa, pdf_din):
        reporte = self.crear_reporte(empresa, 2026, 3, pdf_din, estado="ERROR")

        salida = self.ejecutar()

        reporte.refresh_from_db()
        assert reporte.estado_procesamiento == "PROCESADO"
        assert reporte.unidad == "MILES_BS"
        assert reporte.cuentas.count() == 27
        assert reporte.datos_extraidos_json["total_activo"] == 1639046.67
        assert CODIGOS_TOTALES <= codigos_de_indicadores(reporte)
        assert "Procesados: 1" in salida
        assert "Rechazados por fecha: 0" in salida
        assert "Errores: 0" in salida

    def test_es_idempotente(self, empresa, pdf_din):
        reporte = self.crear_reporte(empresa, 2026, 3, pdf_din)
        self.ejecutar()
        self.ejecutar()
        assert reporte.cuentas.count() == 27
        assert ValorIndicador.objects.filter(
            indicador__reporte=reporte, catalogo_indicador__codigo="TOTAL_ACTIVO"
        ).count() == 1

    def test_rechaza_por_fecha(self, empresa, pdf_din):
        reporte = self.crear_reporte(empresa, 2021, 1, pdf_din)

        salida = self.ejecutar()

        reporte.refresh_from_db()
        assert reporte.estado_procesamiento == "ERROR"
        assert "2026-09-30" in reporte.mensaje_error
        assert reporte.cuentas.count() == 0
        assert "Rechazados por fecha: 1" in salida
        assert "Procesados: 0" in salida

    def test_dry_run_no_guarda_nada(self, empresa, pdf_din):
        reporte = self.crear_reporte(empresa, 2026, 3, pdf_din)
        rechazado = self.crear_reporte(empresa, 2021, 1, pdf_din)

        salida = self.ejecutar("--dry-run")

        reporte.refresh_from_db()
        rechazado.refresh_from_db()
        assert reporte.cuentas.count() == 0
        assert reporte.unidad is None
        assert reporte.datos_extraidos_json == {"total_activo": 1.0}
        assert rechazado.estado_procesamiento == "PROCESADO"
        assert "Procesados: 1" in salida
        assert "Rechazados por fecha: 1" in salida
        assert "DRY RUN" in salida

    def test_filtra_por_empresa(self, empresa, pdf_din):
        otra = Empresa.objects.create(nombre="Otra", codigo_bbv="OTR", sector=empresa.sector)
        self.crear_reporte(otra, 2026, 3, pdf_din)
        propio = self.crear_reporte(empresa, 2026, 3, pdf_din)

        salida = self.ejecutar("--empresa", "din")

        assert propio.cuentas.count() == 27
        assert "Procesados: 1" in salida

    def test_empresa_inexistente_falla(self, empresa):
        with pytest.raises(CommandError):
            self.ejecutar("--empresa", "NOEXISTE")

    def test_pdf_faltante_cuenta_como_error(self, empresa, tmp_path):
        self.crear_reporte(empresa, 2026, 3, tmp_path / "no-existe.pdf")
        salida = self.ejecutar()
        assert "Errores: 1" in salida
