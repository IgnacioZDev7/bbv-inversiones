"""Pruebas del parser de balances generales publicados por la BBV."""
from decimal import Decimal
from pathlib import Path

import pytest

from services.ingestion.pdf_parser import PDFParser, parsear_monto, periodo_de_fecha

RUTA_PDF_DIN_2026 = Path(__file__).parent / "fixtures" / "BG_DIN_2_30SEP2026.pdf"

# El PDF trae 27 cuentas con código de 7 dígitos (11 de activo, 7 de pasivo y 9 de patrimonio).
CODIGOS_DIN_2026 = [
    "1010000", "1020000", "1030000", "1040000", "1050000", "1080000", "1090000",
    "1100000", "1110000", "1130000", "1150000", "2010000", "2020000", "2030000",
    "2050000", "2100000", "2110000", "2150000", "3010000", "3020000", "3030000",
    "3040000", "3050000", "3060000", "3070000", "3080000", "3090000",
]

# Formato histórico (2013-2023): códigos de 5 dígitos, montos enteros, líneas
# de total duplicadas y número de página suelto al final.
TEXTO_HISTORICO_2018 = """INTI S.A.
Balance General al 31 de diciembre de 2018
(Expresado en miles de bolivianos)
COD CUENTA DIN
11100 - Disponibilidades 123,810
11300 - Cuentas por Cobrar a Corto Plazo 118,827
TOTAL ACTIVO CORRIENTE 242,637
12400 - Activo Fijo Neto 576,987
TOTAL ACTIVO NO CORRIENTE 576,987
TOTAL ACTIVO 819,624
TOTAL ACTIVO 819,624
21100 - Deudas Comerciales a Corto Plazo 150,255
TOTAL PASIVO CORRIENTE 150,255
22700 - Previsiones 162,565
TOTAL PASIVO NO CORRIENTE 162,565
TOTAL PASIVO 312,820
31000 - Capital Pagado 506,804
TOTAL PATRIMONIO 506,804
TOTAL PATRIMONIO 506,804
TOTAL PASIVO Y PATRIMONIO 819,624
1
"""

# Formato de la MSC (2025): códigos de 4 dígitos, nombres entre paréntesis y
# dos columnas de montos; la columna de la empresa es la última.
TEXTO_MSC_DOS_COLUMNAS = """MUNICIPIOS
Balance General al 30 de junio de 2025
(Expresado en miles de bolivianos)
MLP MSC
1110 - Disponible 231,240 249,680
1240 - (Depreciación Acumulada del Activo Fijo) -1,790,796 -2,485,212
TOTAL ACTIVO 11,366,245 8,844,223
TOTAL PASIVO 1,279,591 2,573,631
TOTAL PATRIMONIO INSTITUCIONAL 9,870,180 6,270,592
TOTAL PATRIMONIO PUBLICO 216,474 0
TOTAL PATRIMONIO 10,086,654 6,270,592
TOTAL PASIVO Y PATRIMONIO 11,366,245 8,844,223
"""


class TestParsearMonto:
    def test_conserva_el_signo_menos(self):
        assert parsear_monto("-12,457.96") == Decimal("-12457.96")

    def test_parentesis_se_interpretan_como_negativo(self):
        assert parsear_monto("(12,457.96)") == Decimal("-12457.96")

    def test_entero_con_separador_de_miles(self):
        assert parsear_monto("1,634,135") == Decimal("1634135")

    def test_decimal_sin_miles(self):
        assert parsear_monto("433.92") == Decimal("433.92")

    def test_cero(self):
        assert parsear_monto("0.00") == Decimal("0")

    def test_texto_no_numerico_devuelve_none(self):
        assert parsear_monto("Disponibilidades") is None
        assert parsear_monto("") is None


class TestFechaYPeriodo:
    @pytest.mark.parametrize(
        "texto, esperado",
        [
            ("Balance General al 30 de SEPTIEMBRE de 2026", "2026-09-30"),
            ("Balance General al 31 de marzo de 2022", "2022-03-31"),
            ("Balance General al 30 de Junio de 2013", "2013-06-30"),
            ("Balance General al 30 de setiembre de 2015", "2015-09-30"),
            ("BALANCE GENERAL AL 31 DE DICIEMBRE DE 2018", "2018-12-31"),
            ("Balance General al 31 de diciembre del 2018", "2018-12-31"),
        ],
    )
    def test_extrae_fecha_del_encabezado(self, texto, esperado):
        assert PDFParser().extraer_fecha(texto) == esperado

    def test_mes_desconocido_no_inventa_fecha(self):
        assert PDFParser().extraer_fecha("Balance General al 31 de foo de 2018") is None

    def test_sin_fecha_devuelve_none(self):
        assert PDFParser().extraer_fecha("Balance General") is None

    @pytest.mark.parametrize(
        "fecha, periodo",
        [
            ("2026-09-30", (2026, 3)),
            ("2023-03-31", (2023, 1)),
            ("2018-06-30", (2018, 2)),
            ("2018-12-31", (2018, 4)),
        ],
    )
    def test_periodo_de_fecha(self, fecha, periodo):
        assert periodo_de_fecha(fecha) == periodo

    def test_periodo_de_fecha_nula(self):
        assert periodo_de_fecha(None) is None


class TestUnidad:
    def test_detecta_miles_de_bolivianos(self):
        assert PDFParser().extraer_unidad("(Expresado en miles de bolivianos)") == "MILES_BS"

    def test_detecta_unidad_sin_importar_mayusculas(self):
        assert PDFParser().extraer_unidad("(Expresado en miles de Bolivianos)") == "MILES_BS"

    def test_unidad_no_detectada_devuelve_none(self):
        assert PDFParser().extraer_unidad("Balance General") is None


class TestTotales:
    def test_total_negativo_conserva_signo(self):
        totales = PDFParser().extraer_totales(["TOTAL PASIVO CORRIENTE -704,243"])
        assert totales["total_pasivo_corriente"] == -704243.0

    def test_total_entre_parentesis_es_negativo(self):
        totales = PDFParser().extraer_totales(["TOTAL PATRIMONIO (1,500.50)"])
        assert totales["total_patrimonio"] == -1500.5

    def test_pasivo_y_patrimonio_no_pisa_pasivo_ni_patrimonio(self):
        totales = PDFParser().extraer_totales([
            "TOTAL PASIVO 711,118.42",
            "TOTAL PATRIMONIO 927,928.24",
            "TOTAL PASIVO Y PATRIMONIO 1,639,046.67",
        ])
        assert totales["total_pasivo"] == 711118.42
        assert totales["total_patrimonio"] == 927928.24

    def test_espacio_fantasma_en_el_numero(self):
        totales = PDFParser().extraer_totales([
            "TOTAL ACTIVO CORRIENTE 8 32,289",
            "TOTAL ACTIVO 1 ,305,899",
        ])
        assert totales["total_activo_corriente"] == 832289.0
        assert totales["total_activo"] == 1305899.0

    def test_subtotales_de_patrimonio_no_reemplazan_el_total(self):
        lineas = TEXTO_MSC_DOS_COLUMNAS.splitlines()
        totales = PDFParser().extraer_totales(lineas)
        assert totales["total_patrimonio"] == 6270592.0
        assert totales["total_activo"] == 8844223.0


class TestPDFRealDIN2026:
    @pytest.fixture(scope="class")
    def resultado(self):
        return PDFParser().parse(str(RUTA_PDF_DIN_2026))

    def test_parseo_exitoso(self, resultado):
        assert resultado["success"] is True

    def test_fecha_y_periodo(self, resultado):
        assert resultado["fecha_publicacion"] == "2026-09-30"
        assert resultado["gestion"] == 2026
        assert resultado["trimestre"] == 3

    def test_unidad(self, resultado):
        assert resultado["unidad"] == "MILES_BS"

    def test_siete_totales(self, resultado):
        assert resultado["valores_brutos"] == {
            "total_activo_corriente": 986520.32,
            "total_activo_no_corriente": 652526.34,
            "total_activo": 1639046.67,
            "total_pasivo_corriente": 441479.74,
            "total_pasivo_no_corriente": 269638.68,
            "total_pasivo": 711118.42,
            "total_patrimonio": 927928.24,
        }

    def test_extrae_todas_las_cuentas_con_codigo(self, resultado):
        codigos = [c["codigo"] for c in resultado["cuentas"]]
        assert codigos == CODIGOS_DIN_2026

    def test_cuenta_negativa_conserva_signo(self, resultado):
        cuentas = {c["codigo"]: c for c in resultado["cuentas"]}
        assert cuentas["1100000"]["valor"] == Decimal("-12457.96")
        assert cuentas["1100000"]["nombre"] == "Cuentas por Cobrar a Largo Plazo"

    def test_valores_y_nombres_de_cuentas(self, resultado):
        cuentas = {c["codigo"]: c for c in resultado["cuentas"]}
        assert cuentas["1010000"]["valor"] == Decimal("291168.39")
        assert cuentas["1010000"]["nombre"] == "Disponibilidades"
        assert cuentas["3010000"]["valor"] == Decimal("304957.60")
        assert cuentas["3090000"]["valor"] == Decimal("213878.23")
        assert cuentas["1150000"]["valor"] == Decimal("0.00")


class TestFormatosHistoricos:
    def test_formato_historico_codigos_de_cinco_digitos(self):
        resultado = PDFParser().parse_texto(TEXTO_HISTORICO_2018)
        assert resultado["success"] is True
        assert resultado["fecha_publicacion"] == "2018-12-31"
        assert (resultado["gestion"], resultado["trimestre"]) == (2018, 4)
        assert resultado["unidad"] == "MILES_BS"
        codigos = [c["codigo"] for c in resultado["cuentas"]]
        assert codigos == ["11100", "11300", "12400", "21100", "22700", "31000"]
        assert resultado["valores_brutos"]["total_activo"] == 819624.0
        assert resultado["valores_brutos"]["total_pasivo"] == 312820.0
        assert resultado["valores_brutos"]["total_patrimonio"] == 506804.0

    def test_formato_msc_codigos_de_cuatro_digitos_y_dos_columnas(self):
        resultado = PDFParser().parse_texto(TEXTO_MSC_DOS_COLUMNAS)
        cuentas = {c["codigo"]: c for c in resultado["cuentas"]}
        assert cuentas["1110"]["valor"] == Decimal("249680")
        assert cuentas["1240"]["valor"] == Decimal("-2485212")
        assert cuentas["1240"]["nombre"] == "(Depreciación Acumulada del Activo Fijo)"

    def test_codigo_pegado_al_nombre_y_negativo_con_espacio(self):
        # Formato NIB 2019-2020: sin guion entre código y nombre.
        texto = (
            "Balance General al 31 de diciembre de 2019\n"
            "11100Disponibilidades 57,414\n"
            "33000Ajuste Global del Patrimonio - 1,098\n"
            "TOTAL ACTIVO 1 ,305,899\n"
        )
        cuentas = {c["codigo"]: c for c in PDFParser().parse_texto(texto)["cuentas"]}
        assert cuentas["11100"]["nombre"] == "Disponibilidades"
        assert cuentas["11100"]["valor"] == Decimal("57414")
        assert cuentas["33000"]["nombre"] == "Ajuste Global del Patrimonio"
        assert cuentas["33000"]["valor"] == Decimal("-1098")

    def test_codigo_separado_por_espacio_y_de_tres_digitos(self):
        # Formatos VAH 2016 (sin guion) y BIT 2016-2018 (códigos de 3 dígitos).
        texto = (
            "Balance General al 30 de junio de 2016\n"
            "11100 Disponibilidades 113,755\n"
            "11600 Gastos Pagados por Adelantado -\n"
            "227 Previsiones 5,431\n"
            "105 - Disponibilidades 78.40\n"
            "TOTAL ACTIVO 2,374,482\n"
            "1 EFS-BGR-STI-01\n"
        )
        cuentas = {c["codigo"]: c for c in PDFParser().parse_texto(texto)["cuentas"]}
        assert set(cuentas) == {"11100", "227", "105"}
        assert cuentas["11100"]["nombre"] == "Disponibilidades"
        assert cuentas["227"]["valor"] == Decimal("5431")
        assert cuentas["105"]["valor"] == Decimal("78.40")

    def test_cuenta_sin_monto_no_se_registra(self):
        texto = "Balance General al 30 de junio de 2024\n1010000 - Disponibilidades\nTOTAL ACTIVO 10.00\n"
        resultado = PDFParser().parse_texto(texto)
        assert resultado["cuentas"] == []

    def test_codigo_repetido_conserva_el_primero_y_lo_observa(self):
        texto = (
            "Balance General al 30 de junio de 2024\n"
            "1010000 - Disponibilidades 10.00\n"
            "1010000 - Disponibilidades 99.00\n"
            "TOTAL ACTIVO 10.00\n"
        )
        resultado = PDFParser().parse_texto(texto)
        assert [c["valor"] for c in resultado["cuentas"]] == [Decimal("10.00")]
        assert any("1010000" in obs for obs in resultado["observaciones"])

    def test_pdf_sin_montos_falla(self):
        texto = "Balance General al 30 de junio de 2024\n1010000 - Disponibilidades\nTOTAL ACTIVO\n"
        resultado = PDFParser().parse_texto(texto)
        assert resultado["success"] is False
