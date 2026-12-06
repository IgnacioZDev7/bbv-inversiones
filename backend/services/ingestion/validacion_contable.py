"""Validación contable de la serie de reportes procesados.

Servicio puro (sin acceso a la base de datos): recibe reportes ya procesados y
devuelve hallazgos para revisión. No corrige ni descarta nada.
"""
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal

from services.ingestion.cleaners import (
    CAMPOS_TOTALES,
    PREFIJO_CUENTAS_ACTIVO,
    TOLERANCIA_CONTABLE,
    descuadre_contable,
)

ERROR = "ERROR"
REVISION = "REVISION"

ECUACION_CONTABLE = "ECUACION_CONTABLE"
SUBTOTALES_ACTIVO = "SUBTOTALES_ACTIVO"
SUBTOTALES_PASIVO = "SUBTOTALES_PASIVO"
VARIACION_ATIPICA = "VARIACION_ATIPICA"
VARIACION_NO_CALCULABLE = "VARIACION_NO_CALCULABLE"
HUECO_SERIE = "HUECO_SERIE"
ACTIVO_NEGATIVO = "ACTIVO_NEGATIVO"
TOTAL_FALTANTE = "TOTAL_FALTANTE"
PATRIMONIO_NEGATIVO = "PATRIMONIO_NEGATIVO"

TIPOS = (
    ECUACION_CONTABLE,
    SUBTOTALES_ACTIVO,
    SUBTOTALES_PASIVO,
    VARIACION_ATIPICA,
    VARIACION_NO_CALCULABLE,
    HUECO_SERIE,
    ACTIVO_NEGATIVO,
    TOTAL_FALTANTE,
    PATRIMONIO_NEGATIVO,
)

UMBRAL_VARIACION = 50
CAMPOS_VARIACION = ("total_activo", "total_pasivo", "total_patrimonio")
CAMPOS_TOTALES_ACTIVO = ("total_activo", "total_activo_corriente", "total_activo_no_corriente")
CENTESIMOS = Decimal("0.01")


@dataclass
class ReporteValidable:
    """Datos mínimos de un reporte procesado. ``cuentas``: (código, nombre, valor)."""

    empresa: str
    gestion: int
    trimestre: int | None
    totales: dict
    cuentas: list = field(default_factory=list)

    @property
    def periodo(self):
        return (self.gestion, self.trimestre)


@dataclass(frozen=True)
class Hallazgo:
    empresa: str
    gestion: int
    trimestre: int | None
    tipo: str
    severidad: str
    valor_observado: object
    detalle: str


def etiqueta_periodo(gestion, trimestre):
    return f"{gestion}-T{trimestre}"


def _decimal(valor):
    return None if valor is None else Decimal(str(valor))


def _redondear(valor):
    return valor.quantize(CENTESIMOS)


def _trimestre_anterior(gestion, trimestre):
    return (gestion, trimestre - 1) if trimestre > 1 else (gestion - 1, 4)


def _trimestre_siguiente(gestion, trimestre):
    return (gestion, trimestre + 1) if trimestre < 4 else (gestion + 1, 1)


def _es_trimestral(reporte):
    return reporte.trimestre in (1, 2, 3, 4)


class _Validador:
    def __init__(self, tolerancia, umbral_variacion):
        self.tolerancia = _decimal(tolerancia)
        self.umbral = _decimal(umbral_variacion)
        self.hallazgos = []

    def registrar(self, reporte, tipo, severidad, valor, detalle):
        self.hallazgos.append(
            Hallazgo(reporte.empresa, reporte.gestion, reporte.trimestre, tipo, severidad, valor, detalle)
        )

    # Reglas sobre un solo reporte

    def validar_reporte(self, reporte, totales):
        self.total_faltante(reporte, totales)
        self.ecuacion_contable(reporte, totales)
        self.subtotales(reporte, totales, SUBTOTALES_ACTIVO, "activo")
        self.subtotales(reporte, totales, SUBTOTALES_PASIVO, "pasivo")
        self.activo_negativo(reporte, totales)
        self.patrimonio_negativo(reporte, totales)

    def total_faltante(self, reporte, totales):
        faltantes = [campo for campo in CAMPOS_TOTALES if totales.get(campo) is None]
        if faltantes:
            self.registrar(
                reporte, TOTAL_FALTANTE, REVISION, len(faltantes),
                f"Totales nulos o ausentes: {', '.join(faltantes)}.",
            )

    def ecuacion_contable(self, reporte, totales):
        activo, pasivo, patrimonio = (totales.get(c) for c in CAMPOS_VARIACION)
        if None in (activo, pasivo, patrimonio):
            return
        diferencia = descuadre_contable(activo, pasivo, patrimonio)
        if abs(diferencia) > self.tolerancia:
            self.registrar(
                reporte, ECUACION_CONTABLE, ERROR, _redondear(diferencia),
                f"Activo={activo}, Pasivo+Patrimonio={pasivo + patrimonio}, "
                f"Diferencia={_redondear(diferencia)} (tolerancia {self.tolerancia}).",
            )

    def subtotales(self, reporte, totales, tipo, rubro):
        corriente = totales.get(f"total_{rubro}_corriente")
        no_corriente = totales.get(f"total_{rubro}_no_corriente")
        total = totales.get(f"total_{rubro}")
        if None in (corriente, no_corriente, total):
            return
        diferencia = corriente + no_corriente - total
        if abs(diferencia) > self.tolerancia:
            self.registrar(
                reporte, tipo, REVISION, _redondear(diferencia),
                f"{rubro.capitalize()} corriente ({corriente}) + no corriente ({no_corriente}) "
                f"− total ({total}) = {_redondear(diferencia)} (tolerancia {self.tolerancia}).",
            )

    def activo_negativo(self, reporte, totales):
        for codigo, nombre, valor in reporte.cuentas:
            valor = _decimal(valor)
            if str(codigo).startswith(PREFIJO_CUENTAS_ACTIVO) and valor < 0:
                self.registrar(
                    reporte, ACTIVO_NEGATIVO, REVISION, valor,
                    f"Cuenta de activo {codigo} ({nombre}) con valor negativo {valor}.",
                )
        for campo in CAMPOS_TOTALES_ACTIVO:
            valor = totales.get(campo)
            if valor is not None and valor < 0:
                self.registrar(
                    reporte, ACTIVO_NEGATIVO, REVISION, valor,
                    f"El total {campo} es negativo: {valor}.",
                )

    def patrimonio_negativo(self, reporte, totales):
        patrimonio = totales.get("total_patrimonio")
        if patrimonio is not None and patrimonio < 0:
            self.registrar(
                reporte, PATRIMONIO_NEGATIVO, REVISION, patrimonio,
                f"Patrimonio negativo: {patrimonio}.",
            )

    # Reglas sobre la serie de una empresa

    def validar_serie_empresa(self, serie):
        """``serie``: lista ordenada de (reporte, totales) trimestrales de una empresa."""
        for (anterior, totales_anteriores), (actual, totales_actuales) in zip(serie, serie[1:]):
            esperado = _trimestre_anterior(*actual.periodo)
            if anterior.periodo != esperado:
                self.hueco(anterior, actual)
                continue
            for campo in CAMPOS_VARIACION:
                self.variacion(actual, anterior, campo, totales_anteriores.get(campo), totales_actuales.get(campo))

    def hueco(self, anterior, actual):
        faltantes = []
        periodo = _trimestre_siguiente(*anterior.periodo)
        while periodo != actual.periodo:
            faltantes.append(etiqueta_periodo(*periodo))
            periodo = _trimestre_siguiente(*periodo)
        self.registrar(
            actual, HUECO_SERIE, REVISION, len(faltantes),
            f"Sin reporte procesado en {', '.join(faltantes)}; no se compara la variación "
            f"con {etiqueta_periodo(*anterior.periodo)}.",
        )

    def variacion(self, actual, anterior, campo, base, valor):
        if base is None or valor is None:
            return
        periodo_base = etiqueta_periodo(*anterior.periodo)
        if base <= 0:
            self.registrar(
                actual, VARIACION_NO_CALCULABLE, REVISION, base,
                f"Variación de {campo} no calculable: la base en {periodo_base} es {base}.",
            )
            return
        porcentaje = (valor - base) / base * 100
        if abs(porcentaje) > self.umbral:
            self.registrar(
                actual, VARIACION_ATIPICA, REVISION, _redondear(porcentaje),
                f"{campo} pasó de {base} ({periodo_base}) a {valor}: "
                f"{_redondear(porcentaje)} % (umbral ±{self.umbral} %).",
            )


def validar_serie(reportes, tolerancia=TOLERANCIA_CONTABLE, umbral_variacion=UMBRAL_VARIACION):
    """Aplica todas las reglas a una serie de reportes PROCESADOS.

    Devuelve los hallazgos ordenados por empresa y periodo. Las variaciones solo
    se comparan con el trimestre inmediatamente anterior de la misma empresa.
    """
    validador = _Validador(tolerancia, umbral_variacion)
    series = defaultdict(list)

    for reporte in reportes:
        totales = {campo: _decimal(reporte.totales.get(campo)) for campo in CAMPOS_TOTALES}
        validador.validar_reporte(reporte, totales)
        if _es_trimestral(reporte):
            series[reporte.empresa].append((reporte, totales))

    for serie in series.values():
        serie.sort(key=lambda par: par[0].periodo)
        validador.validar_serie_empresa(serie)

    orden_tipo = {tipo: indice for indice, tipo in enumerate(TIPOS)}
    return sorted(
        validador.hallazgos,
        key=lambda h: (h.empresa, h.gestion, h.trimestre or 0, orden_tipo[h.tipo]),
    )
