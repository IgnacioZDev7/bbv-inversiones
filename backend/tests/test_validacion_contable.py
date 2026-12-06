"""Pruebas de la validación contable de la serie de reportes procesados y del
comando validar_contabilidad."""
import csv
from datetime import datetime
from decimal import Decimal
from io import StringIO

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from apps.financials.models import CuentaReporte, Empresa, ReporteFinanciero, SectorEmpresa
from services.ingestion.informe_validacion import generar_markdown
from services.ingestion.validacion_contable import (
    ACTIVO_NEGATIVO,
    ECUACION_CONTABLE,
    ERROR,
    HUECO_SERIE,
    PATRIMONIO_NEGATIVO,
    REVISION,
    SUBTOTALES_ACTIVO,
    SUBTOTALES_PASIVO,
    TOTAL_FALTANTE,
    VARIACION_ATIPICA,
    VARIACION_NO_CALCULABLE,
    Hallazgo,
    ReporteValidable,
    validar_serie,
)

TOTALES_CUADRADOS = {
    "total_activo_corriente": 600.0,
    "total_activo_no_corriente": 400.0,
    "total_activo": 1000.0,
    "total_pasivo_corriente": 300.0,
    "total_pasivo_no_corriente": 100.0,
    "total_pasivo": 400.0,
    "total_patrimonio": 600.0,
}


def reporte(gestion=2024, trimestre=1, empresa="DIN", cuentas=(), **totales):
    return ReporteValidable(
        empresa=empresa,
        gestion=gestion,
        trimestre=trimestre,
        totales={**TOTALES_CUADRADOS, **totales},
        cuentas=list(cuentas),
    )


def escalado(factor, gestion, trimestre, empresa="DIN"):
    """Un balance cuadrado igual al base multiplicado por ``factor``."""
    return reporte(gestion, trimestre, empresa, **{c: v * factor for c, v in TOTALES_CUADRADOS.items()})


def del_tipo(hallazgos, tipo):
    return [h for h in hallazgos if h.tipo == tipo]


class TestReporteSano:
    def test_balance_cuadrado_no_genera_hallazgos(self):
        assert validar_serie([reporte()]) == []

    def test_serie_estable_no_genera_hallazgos(self):
        serie = [escalado(1, 2024, 1), escalado(1.1, 2024, 2), escalado(1.2, 2024, 3)]
        assert validar_serie(serie) == []


class TestEcuacionContable:
    def test_descuadre_mayor_a_tolerancia_es_error_con_diferencia(self):
        hallazgos = validar_serie([reporte(total_patrimonio=605.0)])

        [hallazgo] = del_tipo(hallazgos, ECUACION_CONTABLE)
        assert hallazgo.severidad == ERROR
        assert hallazgo.valor_observado == Decimal("-5")
        assert (hallazgo.empresa, hallazgo.gestion, hallazgo.trimestre) == ("DIN", 2024, 1)
        assert "Diferencia" in hallazgo.detalle

    def test_descuadre_dentro_de_la_tolerancia_no_se_reporta(self):
        assert del_tipo(validar_serie([reporte(total_patrimonio=601.0)]), ECUACION_CONTABLE) == []

    def test_la_tolerancia_es_configurable(self):
        hallazgos = validar_serie([reporte(total_patrimonio=605.0)], tolerancia=10)
        assert del_tipo(hallazgos, ECUACION_CONTABLE) == []


class TestSubtotales:
    def test_activo_corriente_mas_no_corriente_distinto_del_total(self):
        hallazgos = validar_serie([reporte(total_activo_corriente=650.0)])

        [hallazgo] = del_tipo(hallazgos, SUBTOTALES_ACTIVO)
        assert hallazgo.severidad == REVISION
        assert hallazgo.valor_observado == Decimal("50")

    def test_pasivo_corriente_mas_no_corriente_distinto_del_total(self):
        hallazgos = validar_serie([reporte(total_pasivo_no_corriente=90.0)])

        [hallazgo] = del_tipo(hallazgos, SUBTOTALES_PASIVO)
        assert hallazgo.severidad == REVISION
        assert hallazgo.valor_observado == Decimal("-10")

    def test_diferencia_de_redondeo_no_se_reporta(self):
        hallazgos = validar_serie([reporte(total_activo_corriente=600.6, total_pasivo_corriente=299.5)])
        assert del_tipo(hallazgos, SUBTOTALES_ACTIVO) == []
        assert del_tipo(hallazgos, SUBTOTALES_PASIVO) == []


class TestVariacionAtipica:
    def test_variacion_mayor_al_umbral_contra_el_trimestre_anterior(self):
        hallazgos = validar_serie([escalado(1, 2024, 1), escalado(1.6, 2024, 2)])

        variaciones = del_tipo(hallazgos, VARIACION_ATIPICA)
        assert {h.severidad for h in variaciones} == {REVISION}
        assert all((h.gestion, h.trimestre) == (2024, 2) for h in variaciones)
        assert len(variaciones) == 3  # activo, pasivo y patrimonio
        assert all(h.valor_observado == Decimal("60.00") for h in variaciones)
        assert any("total_activo" in h.detalle and "2024-T1" in h.detalle for h in variaciones)

    def test_caida_mayor_al_umbral_tambien_se_reporta(self):
        hallazgos = validar_serie([escalado(1, 2024, 1), escalado(0.4, 2024, 2)])
        assert {h.valor_observado for h in del_tipo(hallazgos, VARIACION_ATIPICA)} == {Decimal("-60.00")}

    def test_variacion_justo_en_el_umbral_no_se_reporta(self):
        hallazgos = validar_serie([escalado(1, 2024, 1), escalado(1.5, 2024, 2)])
        assert del_tipo(hallazgos, VARIACION_ATIPICA) == []

    def test_el_umbral_es_configurable(self):
        hallazgos = validar_serie([escalado(1, 2024, 1), escalado(1.3, 2024, 2)], umbral_variacion=20)
        assert len(del_tipo(hallazgos, VARIACION_ATIPICA)) == 3

    def test_cambio_de_gestion_compara_t4_con_t1_siguiente(self):
        hallazgos = validar_serie([escalado(1, 2023, 4), escalado(2, 2024, 1)])
        assert len(del_tipo(hallazgos, VARIACION_ATIPICA)) == 3
        assert del_tipo(hallazgos, HUECO_SERIE) == []

    def test_no_mezcla_empresas(self):
        hallazgos = validar_serie([escalado(1, 2024, 1, "AAA"), escalado(5, 2024, 2, "BBB")])
        assert del_tipo(hallazgos, VARIACION_ATIPICA) == []
        assert del_tipo(hallazgos, HUECO_SERIE) == []

    def test_el_orden_de_entrada_no_importa(self):
        hallazgos = validar_serie([escalado(1.6, 2024, 2), escalado(1, 2024, 1)])
        assert all((h.gestion, h.trimestre) == (2024, 2) for h in del_tipo(hallazgos, VARIACION_ATIPICA))


class TestHuecoSerie:
    def test_hueco_se_registra_y_no_compara_con_un_trimestre_mas_viejo(self):
        hallazgos = validar_serie([escalado(1, 2024, 1), escalado(3, 2024, 3)])

        [hueco] = del_tipo(hallazgos, HUECO_SERIE)
        assert hueco.severidad == REVISION
        assert (hueco.gestion, hueco.trimestre) == (2024, 3)
        assert "2024-T2" in hueco.detalle
        assert del_tipo(hallazgos, VARIACION_ATIPICA) == []

    def test_hueco_entre_gestiones_lista_los_trimestres_faltantes(self):
        hallazgos = validar_serie([escalado(1, 2023, 3), escalado(1, 2024, 2)])

        [hueco] = del_tipo(hallazgos, HUECO_SERIE)
        assert hueco.valor_observado == 2
        assert "2023-T4" in hueco.detalle and "2024-T1" in hueco.detalle

    def test_el_primer_reporte_de_la_serie_no_es_hueco(self):
        assert del_tipo(validar_serie([escalado(1, 2024, 3)]), HUECO_SERIE) == []


class TestVariacionNoCalculable:
    def test_base_cero_no_divide_y_se_reporta_aparte(self):
        anterior = reporte(2024, 1, total_pasivo_corriente=0.0, total_pasivo_no_corriente=0.0,
                           total_pasivo=0.0, total_patrimonio=1000.0)
        hallazgos = validar_serie([anterior, escalado(1, 2024, 2)])

        [no_calculable] = del_tipo(hallazgos, VARIACION_NO_CALCULABLE)
        assert no_calculable.severidad == REVISION
        assert "total_pasivo" in no_calculable.detalle
        assert no_calculable.valor_observado == Decimal("0")
        assert not any("total_pasivo" in h.detalle for h in del_tipo(hallazgos, VARIACION_ATIPICA))

    def test_base_negativa_no_se_calcula(self):
        anterior = reporte(2024, 1, total_pasivo=1100.0, total_pasivo_no_corriente=800.0,
                           total_patrimonio=-100.0)
        hallazgos = validar_serie([anterior, escalado(1, 2024, 2)])

        [no_calculable] = del_tipo(hallazgos, VARIACION_NO_CALCULABLE)
        assert "total_patrimonio" in no_calculable.detalle
        assert no_calculable.valor_observado == Decimal("-100")


class TestActivoNegativo:
    def test_cuenta_de_activo_negativa_se_marca(self):
        cuentas = [
            ("1010000", "Disponibilidades", Decimal("100.00")),
            ("1100000", "Cuentas por Cobrar a Largo Plazo", Decimal("-12457.96")),
            ("3040000", "Reservas", Decimal("-5.00")),
            ("2010000", "Deudas Comerciales", Decimal("-1.00")),
        ]
        hallazgos = validar_serie([reporte(cuentas=cuentas)])

        [hallazgo] = del_tipo(hallazgos, ACTIVO_NEGATIVO)
        assert hallazgo.severidad == REVISION
        assert hallazgo.valor_observado == Decimal("-12457.96")
        assert "1100000" in hallazgo.detalle

    def test_total_de_activo_negativo_se_marca(self):
        hallazgos = validar_serie([reporte(total_activo=-1000.0, total_activo_corriente=-600.0,
                                           total_activo_no_corriente=-400.0,
                                           total_pasivo=-400.0, total_pasivo_corriente=-300.0,
                                           total_pasivo_no_corriente=-100.0, total_patrimonio=-600.0)])

        negativos = del_tipo(hallazgos, ACTIVO_NEGATIVO)
        assert len(negativos) == 3  # total_activo, corriente y no corriente
        assert {h.valor_observado for h in negativos} == {Decimal("-1000"), Decimal("-600"), Decimal("-400")}
        assert any("total_activo " in h.detalle for h in negativos)


class TestTotalFaltante:
    def test_total_nulo_se_marca_y_no_rompe_las_otras_reglas(self):
        hallazgos = validar_serie([reporte(total_pasivo=None, total_activo_corriente=None)])

        [faltante] = del_tipo(hallazgos, TOTAL_FALTANTE)
        assert faltante.severidad == REVISION
        assert faltante.valor_observado == 2
        assert "total_pasivo" in faltante.detalle and "total_activo_corriente" in faltante.detalle
        assert del_tipo(hallazgos, ECUACION_CONTABLE) == []
        assert del_tipo(hallazgos, SUBTOTALES_ACTIVO) == []

    def test_total_ausente_del_json_cuenta_como_faltante(self):
        totales = {k: v for k, v in TOTALES_CUADRADOS.items() if k != "total_patrimonio"}
        hallazgos = validar_serie([ReporteValidable("DIN", 2024, 1, totales, [])])
        assert len(del_tipo(hallazgos, TOTAL_FALTANTE)) == 1

    def test_total_faltante_no_compara_variacion_de_ese_total(self):
        hallazgos = validar_serie([escalado(1, 2024, 1), reporte(2024, 2, total_patrimonio=None)])
        assert del_tipo(hallazgos, VARIACION_ATIPICA) == []
        assert del_tipo(hallazgos, VARIACION_NO_CALCULABLE) == []


class TestPatrimonioNegativo:
    def test_patrimonio_negativo_se_marca(self):
        hallazgos = validar_serie([reporte(total_pasivo=1100.0, total_pasivo_no_corriente=800.0,
                                           total_patrimonio=-100.0)])

        [hallazgo] = del_tipo(hallazgos, PATRIMONIO_NEGATIVO)
        assert hallazgo.severidad == REVISION
        assert hallazgo.valor_observado == Decimal("-100")
        assert del_tipo(hallazgos, ECUACION_CONTABLE) == []


class TestInformeMarkdown:
    def test_resume_variaciones_con_los_tres_peores_casos(self):
        hallazgos = [
            Hallazgo("DIN", 2024, t, VARIACION_ATIPICA, REVISION, Decimal(v), f"caso {v}")
            for t, v in ((1, "60"), (2, "-300"), (3, "75"), (4, "200"))
        ]
        md = generar_markdown(hallazgos, {"tolerancia": 1}, datetime(2026, 12, 6, 10, 0))

        assert "caso -300" in md and "caso 200" in md and "caso 75" in md
        assert "caso 60" not in md

    def test_escapa_barras_verticales_en_las_tablas(self):
        hallazgos = [Hallazgo("DIN", 2024, 1, ECUACION_CONTABLE, ERROR, Decimal("5"), "a | b")]
        md = generar_markdown(hallazgos, {}, datetime(2026, 12, 6))
        assert "a \\| b" in md


@pytest.fixture
def datos_bd(db):
    sector = SectorEmpresa.objects.create(nombre="Farmacéutico")
    din = Empresa.objects.create(nombre="Droguería INTI S.A.", codigo_bbv="DIN", sector=sector)
    otra = Empresa.objects.create(nombre="Otra S.A.", codigo_bbv="OTR", sector=sector)

    def crear(empresa, gestion, trimestre, estado="PROCESADO", **totales):
        return ReporteFinanciero.objects.create(
            empresa=empresa, gestion=gestion, trimestre=trimestre, tipo_periodo="TRIMESTRAL",
            estado_procesamiento=estado,
            datos_extraidos_json={**TOTALES_CUADRADOS, **totales, "observaciones": []},
        )

    crear(din, 2024, 1)
    descuadrado = crear(din, 2024, 2, total_patrimonio=700.0)
    CuentaReporte.objects.create(reporte=descuadrado, codigo="1100000", nombre="Cuentas | LP",
                                 valor=Decimal("-50.00"))
    crear(din, 2024, 4, total_activo=3000.0, total_activo_corriente=2000.0,
          total_activo_no_corriente=1000.0, total_pasivo=1200.0, total_pasivo_corriente=900.0,
          total_pasivo_no_corriente=300.0, total_patrimonio=1800.0)
    # Un reporte en ERROR no se valida.
    crear(din, 2025, 1, estado="ERROR", total_patrimonio=99999.0)
    crear(otra, 2024, 1, total_pasivo=1100.0, total_pasivo_no_corriente=800.0, total_patrimonio=-100.0)
    return din, otra


@pytest.mark.django_db
class TestComandoValidarContabilidad:
    def ejecutar(self, *args):
        salida = StringIO()
        call_command("validar_contabilidad", *args, stdout=salida, stderr=StringIO())
        return salida.getvalue()

    def test_genera_csv_y_markdown(self, datos_bd, tmp_path):
        ruta_csv = tmp_path / "hallazgos.csv"
        ruta_md = tmp_path / "informe.md"

        salida = self.ejecutar("--csv", str(ruta_csv), "--md", str(ruta_md))

        with open(ruta_csv, encoding="utf-8-sig", newline="") as archivo:
            filas = list(csv.DictReader(archivo))
        assert set(filas[0]) == {
            "empresa", "gestion", "trimestre", "tipo", "severidad", "valor_observado", "detalle",
        }
        tipos = {(f["empresa"], f["gestion"], f["trimestre"], f["tipo"]) for f in filas}
        assert ("DIN", "2024", "2", ECUACION_CONTABLE) in tipos
        assert ("DIN", "2024", "2", ACTIVO_NEGATIVO) in tipos
        assert ("DIN", "2024", "4", HUECO_SERIE) in tipos
        assert ("OTR", "2024", "1", PATRIMONIO_NEGATIVO) in tipos
        assert not any(f["gestion"] == "2025" for f in filas)

        md = ruta_md.read_text(encoding="utf-8")
        assert "# Informe de validación contable" in md
        assert "Tolerancia" in md and "Umbral de variación" in md
        assert ECUACION_CONTABLE in md and PATRIMONIO_NEGATIVO in md
        assert "Cuentas \\| LP" in md
        assert "Empresas con más hallazgos" in md
        assert "Total de hallazgos" in salida

    def test_filtra_por_empresa(self, datos_bd, tmp_path):
        ruta_csv = tmp_path / "hallazgos.csv"
        self.ejecutar("--empresa", "otr", "--csv", str(ruta_csv))

        with open(ruta_csv, encoding="utf-8-sig", newline="") as archivo:
            filas = list(csv.DictReader(archivo))
        assert filas and {f["empresa"] for f in filas} == {"OTR"}

    def test_empresa_inexistente_falla(self, datos_bd):
        with pytest.raises(CommandError):
            self.ejecutar("--empresa", "XXX")

    def test_tolerancia_y_umbral_se_aplican(self, datos_bd, tmp_path):
        ruta_csv = tmp_path / "hallazgos.csv"
        self.ejecutar("--empresa", "DIN", "--tolerancia", "1000", "--umbral-variacion", "500",
                      "--csv", str(ruta_csv))

        with open(ruta_csv, encoding="utf-8-sig", newline="") as archivo:
            tipos = {f["tipo"] for f in csv.DictReader(archivo)}
        assert ECUACION_CONTABLE not in tipos
        assert VARIACION_ATIPICA not in tipos

    def test_parametros_invalidos_fallan(self, datos_bd):
        with pytest.raises(CommandError):
            self.ejecutar("--tolerancia", "-1")
        with pytest.raises(CommandError):
            self.ejecutar("--umbral-variacion", "0")

    def test_no_escribe_en_la_base_de_datos(self, datos_bd, tmp_path):
        antes = list(ReporteFinanciero.objects.order_by("pk").values_list("pk", "updated_at"))
        cuentas = CuentaReporte.objects.count()

        self.ejecutar("--csv", str(tmp_path / "h.csv"), "--md", str(tmp_path / "i.md"))

        assert list(ReporteFinanciero.objects.order_by("pk").values_list("pk", "updated_at")) == antes
        assert CuentaReporte.objects.count() == cuentas
