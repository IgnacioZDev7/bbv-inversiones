"""Persistencia de ValorIndicador compartida por el pipeline, el recálculo y el reparseo."""
from decimal import Decimal

from apps.analytics.models import CatalogoIndicador, IndicadorFinanciero, ValorIndicador
from services.analytics.codigos_indicadores import (
    CATALOGO_INDICADORES,
    CODIGOS_OBSOLETOS,
    codigo_de_clave,
)


def obtener_indicador(reporte):
    """Cabecera de indicadores del reporte (la primera si hubiera varias)."""
    indicador = IndicadorFinanciero.objects.filter(reporte=reporte).order_by("id_indicador").first()
    return indicador or IndicadorFinanciero.objects.create(reporte=reporte)


def _catalogo(codigo):
    definicion = CATALOGO_INDICADORES[codigo]
    catalogo, _ = CatalogoIndicador.objects.get_or_create(
        codigo=codigo,
        defaults={"nombre": definicion["nombre"], "formula": definicion["formula"]},
    )
    return catalogo


def guardar_indicadores(reporte, valores_limpios, indicadores):
    """Inserta o actualiza (sin borrar) los totales TOTAL_* y los indicadores calculados.

    Solo elimina los valores con códigos obsoletos del antiguo AnalysisEngine.
    Devuelve la cabecera IndicadorFinanciero del reporte.
    """
    indicador = obtener_indicador(reporte)
    for clave, valor in {**valores_limpios, **indicadores}.items():
        if valor is None:
            continue
        ValorIndicador.objects.update_or_create(
            indicador=indicador,
            catalogo_indicador=_catalogo(codigo_de_clave(clave)),
            defaults={"valor": Decimal(str(valor))},
        )
    ValorIndicador.objects.filter(
        indicador=indicador, catalogo_indicador__codigo__in=CODIGOS_OBSOLETOS
    ).delete()
    return indicador
