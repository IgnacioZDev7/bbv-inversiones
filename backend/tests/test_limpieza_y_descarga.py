"""Pruebas de la limpieza de datos extraídos y de los candidatos del descargador."""
from decimal import Decimal

import pytest

from services.ingestion.bbv_downloader import BBVDownloader
from services.ingestion.cleaners import DataCleaner

TOTALES_CUADRADOS = {
    "total_activo_corriente": 600.0,
    "total_activo_no_corriente": 400.0,
    "total_activo": 1000.0,
    "total_pasivo_corriente": 300.0,
    "total_pasivo_no_corriente": 100.0,
    "total_pasivo": 400.0,
    "total_patrimonio": 600.0,
}


class TestLimpieza:
    def test_balance_cuadrado_sin_observaciones(self):
        resultado = DataCleaner().clean(TOTALES_CUADRADOS, cuentas=[])
        assert resultado["success"] is True
        assert resultado["observaciones"] == []

    def test_activo_negativo_se_marca_para_revision_sin_descartarse(self):
        cuentas = [
            {"codigo": "1010000", "nombre": "Disponibilidades", "valor": Decimal("100.00")},
            {"codigo": "1100000", "nombre": "Cuentas por Cobrar a Largo Plazo", "valor": Decimal("-12457.96")},
            {"codigo": "3040000", "nombre": "Reservas", "valor": Decimal("-5.00")},
        ]
        resultado = DataCleaner().clean(TOTALES_CUADRADOS, cuentas=cuentas)
        assert resultado["success"] is True
        assert resultado["cuentas"] == cuentas
        assert len(resultado["observaciones"]) == 1
        assert "1100000" in resultado["observaciones"][0]
        assert "revisión" in resultado["observaciones"][0]

    def test_balance_descuadrado_queda_para_revision_sin_error(self):
        descuadrado = {**TOTALES_CUADRADOS, "total_patrimonio": 700.0}
        resultado = DataCleaner().clean(descuadrado, cuentas=[])
        assert resultado["success"] is True
        assert any("no cuadra" in motivo for motivo in resultado["motivos_revision"])

    def test_activo_total_nulo_sigue_siendo_error(self):
        resultado = DataCleaner().clean({**TOTALES_CUADRADOS, "total_activo": 0.0}, cuentas=[])
        assert resultado["success"] is False

    def test_pasivo_y_patrimonio_con_signo_negativo_conservan_el_valor_del_pdf(self):
        # Formato MSC 2025-T3: saldos acreedores con signo menos (A + P + Pat = 0).
        acreedores = {
            "total_activo_corriente": 344973.0,
            "total_activo_no_corriente": 8438939.0,
            "total_activo": 8783912.0,
            "total_pasivo_corriente": -704243.0,
            "total_pasivo_no_corriente": -1826244.0,
            "total_pasivo": -2530487.0,
            "total_patrimonio": -6253425.0,
        }
        resultado = DataCleaner().clean(acreedores, cuentas=[])
        assert resultado["success"] is True
        limpios = resultado["valores_limpios"]
        assert limpios == acreedores
        assert resultado["motivos_revision"]
        assert resultado["sugerencias"]

    def test_sin_cuentas_es_compatible(self):
        resultado = DataCleaner().clean(TOTALES_CUADRADOS)
        assert resultado["success"] is True


class TestCandidatosDescarga:
    @pytest.mark.parametrize(
        "trimestre, mes, fecha, ajenos",
        [
            (1, "03", "31MAR", ["06", "09", "12", "30JUN", "30SEP", "31DIC", "31DEC"]),
            (2, "06", "30JUN", ["03", "09", "12", "31MAR", "30SEP", "31DIC", "31DEC"]),
            (3, "09", "30SEP", ["03", "06", "12", "31MAR", "30JUN", "31DIC", "31DEC"]),
            (4, "12", "31DIC", ["03", "06", "09", "31MAR", "30JUN", "30SEP"]),
        ],
    )
    def test_solo_genera_fechas_del_mismo_trimestre(self, trimestre, mes, fecha, ajenos):
        candidatos = BBVDownloader()._generate_candidates("NUT", 2021, trimestre)
        assert f"2021{mes}_NUT_EEFF_BG.PDF" in candidatos
        assert f"BG_NUT_2_{fecha}2021.pdf" in candidatos
        for candidato in candidatos:
            for ajeno in ajenos:
                assert not candidato.startswith(f"2021{ajeno}_"), candidato
                assert f"_{ajeno}2021" not in candidato, candidato
