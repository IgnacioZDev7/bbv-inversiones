"""Pruebas de la regla de revisión contable: nunca se invierten signos; un pasivo
negativo o un descuadre de la ecuación dejan el reporte EN REVISIÓN (sin
indicadores) y, si un cambio de signo haría cuadrar el balance, se guarda como
sugerencia sin aplicarla."""
from decimal import Decimal
from io import StringIO

import pytest
from django.core.management import call_command

from apps.analytics.models import IndicadorFinanciero
from apps.financials.models import Empresa, ReporteFinanciero, SectorEmpresa
from services.ingestion.cleaners import DataCleaner
from services.ingestion.procesamiento import PROCESADO, REVISION, procesar_pdf

TOTALES_CUADRADOS = {
    "total_activo_corriente": 600.0,
    "total_activo_no_corriente": 400.0,
    "total_activo": 1000.0,
    "total_pasivo_corriente": 300.0,
    "total_pasivo_no_corriente": 100.0,
    "total_pasivo": 400.0,
    "total_patrimonio": 600.0,
}

# Formato MSC 2025-T3: pasivo y patrimonio con signo menos (A + P + Pat = 0).
TOTALES_MSC_2025_T3 = {
    "total_activo_corriente": 344973.0,
    "total_activo_no_corriente": 8438939.0,
    "total_activo": 8783912.0,
    "total_pasivo_corriente": -704243.0,
    "total_pasivo_no_corriente": -1826244.0,
    "total_pasivo": -2530487.0,
    "total_patrimonio": -6253425.0,
}

PASIVO_NEGATIVO_CUADRADO = {**TOTALES_CUADRADOS, "total_pasivo": -100.0, "total_patrimonio": 1100.0}
PATRIMONIO_NEGATIVO_CUADRADO = {**TOTALES_CUADRADOS, "total_pasivo": 1200.0, "total_patrimonio": -200.0}
# El PDF trae el patrimonio en positivo, pero solo cuadra si fuera negativo.
DESCUADRE_POR_SIGNO_DE_PATRIMONIO = {**TOTALES_CUADRADOS, "total_pasivo": 1200.0, "total_patrimonio": 200.0}
DESCUADRE_SIN_ARREGLO = {**TOTALES_CUADRADOS, "total_patrimonio": 700.0}

CUENTAS = [
    {"codigo": "1010000", "nombre": "Disponibilidades", "valor": Decimal("100.00")},
    {"codigo": "2010000", "nombre": "Deudas Comerciales", "valor": Decimal("-50.00")},
]


class ParserFalso:
    """Devuelve un resultado de parseo fijo con los totales indicados."""

    def __init__(self, totales, gestion=2025, trimestre=3):
        self.totales = totales
        self.gestion = gestion
        self.trimestre = trimestre

    def parse(self, ruta_pdf):
        return {
            "success": True,
            "fecha_publicacion": f"{self.gestion}-09-30",
            "gestion": self.gestion,
            "trimestre": self.trimestre,
            "unidad": "MILES_BS",
            "valores_brutos": dict(self.totales),
            "cuentas": list(CUENTAS),
            "observaciones": [],
        }


class TestReglaDeRevisionEnLimpieza:
    def test_balance_cuadrado_no_requiere_revision(self):
        resultado = DataCleaner().clean(TOTALES_CUADRADOS, cuentas=[])
        assert resultado["success"] is True
        assert resultado["motivos_revision"] == []
        assert resultado["sugerencias"] == []

    def test_pasivo_negativo_requiere_revision_con_valor_original(self):
        resultado = DataCleaner().clean(PASIVO_NEGATIVO_CUADRADO, cuentas=[])
        assert resultado["success"] is True
        assert resultado["valores_limpios"]["total_pasivo"] == -100.0
        assert any("pasivo" in motivo.lower() for motivo in resultado["motivos_revision"])
        assert resultado["sugerencias"] == []

    def test_patrimonio_negativo_que_cuadra_solo_se_observa(self):
        resultado = DataCleaner().clean(PATRIMONIO_NEGATIVO_CUADRADO, cuentas=[])
        assert resultado["success"] is True
        assert resultado["motivos_revision"] == []
        assert resultado["valores_limpios"]["total_patrimonio"] == -200.0
        assert any("patrimonio" in obs.lower() for obs in resultado["observaciones"])

    def test_descuadre_sin_combinacion_posible_requiere_revision_sin_sugerencia(self):
        resultado = DataCleaner().clean(DESCUADRE_SIN_ARREGLO, cuentas=[])
        assert resultado["success"] is True
        assert any("no cuadra" in motivo for motivo in resultado["motivos_revision"])
        assert resultado["sugerencias"] == []
        assert resultado["valores_limpios"]["total_patrimonio"] == 700.0

    def test_descuadre_que_cuadra_invirtiendo_el_patrimonio_se_sugiere(self):
        resultado = DataCleaner().clean(DESCUADRE_POR_SIGNO_DE_PATRIMONIO, cuentas=[])
        assert any("no cuadra" in motivo for motivo in resultado["motivos_revision"])
        assert len(resultado["sugerencias"]) == 1
        sugerencia = resultado["sugerencias"][0]
        assert "patrimonio" in sugerencia["descripcion"]
        assert sugerencia["valores_sugeridos"] == {"total_patrimonio": -200.0}
        assert resultado["valores_limpios"]["total_patrimonio"] == 200.0

    def test_msc_2025_t3_no_se_invierte_y_se_sugiere_invertir_ambos(self):
        resultado = DataCleaner().clean(TOTALES_MSC_2025_T3, cuentas=[])
        assert resultado["success"] is True
        limpios = resultado["valores_limpios"]
        assert limpios["total_pasivo"] == -2530487.0
        assert limpios["total_pasivo_corriente"] == -704243.0
        assert limpios["total_patrimonio"] == -6253425.0
        motivos = " ".join(resultado["motivos_revision"])
        assert "pasivo" in motivos.lower()
        assert "no cuadra" in motivos
        assert len(resultado["sugerencias"]) == 1
        sugerencia = resultado["sugerencias"][0]
        assert "pasivo" in sugerencia["descripcion"] and "patrimonio" in sugerencia["descripcion"]
        assert sugerencia["valores_sugeridos"] == {
            "total_pasivo_corriente": 704243.0,
            "total_pasivo_no_corriente": 1826244.0,
            "total_pasivo": 2530487.0,
            "total_patrimonio": 6253425.0,
        }


@pytest.fixture
def reporte(db):
    sector = SectorEmpresa.objects.create(nombre="Industrial")
    empresa = Empresa.objects.create(nombre="Empresa de Prueba S.A.", codigo_bbv="MSC", sector=sector)
    return ReporteFinanciero.objects.create(
        empresa=empresa, gestion=2025, trimestre=3, tipo_periodo="TRIMESTRAL",
        estado_procesamiento="DESCARGADO",
    )


def procesar(reporte, totales):
    resultado = procesar_pdf(reporte, "no-se-usa.pdf", parser=ParserFalso(totales))
    reporte.refresh_from_db()
    return resultado


@pytest.mark.django_db
class TestPersistenciaDeReportesEnRevision:
    def test_pasivo_negativo_queda_en_revision_con_valor_original(self, reporte):
        resultado = procesar(reporte, PASIVO_NEGATIVO_CUADRADO)

        assert resultado["estado"] == REVISION
        assert reporte.estado_procesamiento == "REVISION"
        assert reporte.datos_extraidos_json["total_pasivo"] == -100.0
        assert "pasivo" in reporte.mensaje_error.lower()
        assert reporte.cuentas.count() == len(CUENTAS)
        assert reporte.cuentas.get(codigo="2010000").valor == Decimal("-50.00")
        assert not IndicadorFinanciero.objects.filter(reporte=reporte).exists()

    def test_patrimonio_negativo_que_cuadra_queda_procesado_con_observacion(self, reporte):
        resultado = procesar(reporte, PATRIMONIO_NEGATIVO_CUADRADO)

        assert resultado["estado"] == PROCESADO
        assert reporte.estado_procesamiento == "PROCESADO"
        assert reporte.datos_extraidos_json["total_patrimonio"] == -200.0
        assert any("patrimonio" in obs.lower() for obs in reporte.datos_extraidos_json["observaciones"])
        assert IndicadorFinanciero.objects.filter(reporte=reporte).exists()

    def test_descuadre_con_sugerencia_queda_en_revision_sin_aplicarla(self, reporte):
        procesar(reporte, TOTALES_MSC_2025_T3)

        datos = reporte.datos_extraidos_json
        assert reporte.estado_procesamiento == "REVISION"
        assert datos["total_pasivo"] == -2530487.0
        assert datos["total_patrimonio"] == -6253425.0
        assert len(datos["sugerencias"]) == 1
        assert datos["sugerencias"][0]["valores_sugeridos"]["total_pasivo"] == 2530487.0
        assert "no cuadra" in reporte.mensaje_error
        assert not IndicadorFinanciero.objects.filter(reporte=reporte).exists()

    def test_descuadre_sin_combinacion_posible_queda_en_revision_sin_sugerencia(self, reporte):
        procesar(reporte, DESCUADRE_SIN_ARREGLO)

        assert reporte.estado_procesamiento == "REVISION"
        assert reporte.datos_extraidos_json["sugerencias"] == []
        assert reporte.datos_extraidos_json["total_patrimonio"] == 700.0
        assert "no cuadra" in reporte.mensaje_error

    def test_revision_borra_indicadores_de_un_procesamiento_anterior(self, reporte):
        procesar(reporte, TOTALES_CUADRADOS)
        assert IndicadorFinanciero.objects.filter(reporte=reporte).exists()

        procesar(reporte, DESCUADRE_SIN_ARREGLO)

        assert reporte.estado_procesamiento == "REVISION"
        assert not IndicadorFinanciero.objects.filter(reporte=reporte).exists()

    def test_reprocesar_un_reporte_en_revision_que_ya_cuadra_lo_deja_procesado(self, reporte):
        procesar(reporte, DESCUADRE_SIN_ARREGLO)
        procesar(reporte, TOTALES_CUADRADOS)

        assert reporte.estado_procesamiento == "PROCESADO"
        assert reporte.mensaje_error is None
        assert "sugerencias" not in reporte.datos_extraidos_json
        assert IndicadorFinanciero.objects.filter(reporte=reporte).exists()

    def test_dry_run_no_guarda_la_revision(self, reporte):
        resultado = procesar_pdf(reporte, "x.pdf", guardar=False, parser=ParserFalso(DESCUADRE_SIN_ARREGLO))
        reporte.refresh_from_db()

        assert resultado["estado"] == REVISION
        assert reporte.estado_procesamiento == "DESCARGADO"


@pytest.mark.django_db
class TestPipelineYComandoConRevision:
    def test_pipeline_deja_el_reporte_en_revision(self, reporte):
        from services.ingestion.pipeline import FinancialPipeline

        pipeline = FinancialPipeline()
        pipeline.parser = ParserFalso(TOTALES_MSC_2025_T3)
        pipeline.downloader.download_report = lambda *args: {
            "success": True, "url": "https://www.bbv.com.bo/x.pdf", "ruta_archivo_local": "x.pdf",
            "nombre_archivo": "x.pdf", "hash_archivo": "h", "tamano_bytes": 1,
        }

        resultado = pipeline.procesar_reporte(reporte.empresa, 2025, 3)

        reporte.refresh_from_db()
        assert resultado["success"] is False
        assert resultado["en_revision"] is True
        assert reporte.estado_procesamiento == "REVISION"
        assert reporte.datos_extraidos_json["total_pasivo"] == -2530487.0
        assert not IndicadorFinanciero.objects.filter(reporte=reporte).exists()

    def test_reparsear_cuenta_los_reportes_en_revision_aparte(self, reporte, tmp_path, monkeypatch):
        from apps.financials.management.commands import reparsear_reportes

        ruta = tmp_path / "BG_MSC_2_30SEP2025.pdf"
        ruta.write_bytes(b"%PDF-1.4")
        reporte.ruta_archivo = str(ruta)
        reporte.save()
        monkeypatch.setattr(reparsear_reportes, "PDFParser", lambda: ParserFalso(TOTALES_MSC_2025_T3))

        salida = StringIO()
        call_command("reparsear_reportes", stdout=salida, stderr=StringIO())

        reporte.refresh_from_db()
        assert reporte.estado_procesamiento == "REVISION"
        assert "En revisión: 1" in salida.getvalue()
        assert "Procesados: 0" in salida.getvalue()
        assert "Errores: 0" in salida.getvalue()
