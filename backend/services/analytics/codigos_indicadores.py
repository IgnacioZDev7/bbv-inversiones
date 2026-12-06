"""Fuente única de verdad de los códigos de indicadores (CatalogoIndicador.codigo).

El pipeline de ingesta, el recálculo (AnalysisEngine) y el comando
reparsear_reportes persisten ValorIndicador exclusivamente con estos códigos.
"""

CATALOGO_INDICADORES = {
    # Totales del balance general (en la unidad del reporte).
    "TOTAL_ACTIVO_CORRIENTE": {"nombre": "Total Activo Corriente", "formula": "Total extraído del balance"},
    "TOTAL_ACTIVO_NO_CORRIENTE": {"nombre": "Total Activo No Corriente", "formula": "Total extraído del balance"},
    "TOTAL_ACTIVO": {"nombre": "Total Activo", "formula": "Total extraído del balance"},
    "TOTAL_PASIVO_CORRIENTE": {"nombre": "Total Pasivo Corriente", "formula": "Total extraído del balance"},
    "TOTAL_PASIVO_NO_CORRIENTE": {"nombre": "Total Pasivo No Corriente", "formula": "Total extraído del balance"},
    "TOTAL_PASIVO": {"nombre": "Total Pasivo", "formula": "Total extraído del balance"},
    "TOTAL_PATRIMONIO": {"nombre": "Total Patrimonio", "formula": "Total extraído del balance"},
    # Indicadores calculados.
    "LIQUIDEZ_CORRIENTE": {"nombre": "Liquidez Corriente", "formula": "Activo Corriente / Pasivo Corriente"},
    "CAPITAL_TRABAJO": {"nombre": "Capital de Trabajo", "formula": "Activo Corriente - Pasivo Corriente"},
    "ENDEUDAMIENTO": {"nombre": "Ratio de Endeudamiento", "formula": "Pasivo Total / Activo Total"},
}

# Códigos que usaba el antiguo AnalysisEngine. Se eliminan del reporte al
# recalcular para no duplicar indicadores con nombres distintos.
CODIGOS_OBSOLETOS = ("LIQ_CORR", "CAP_TRAB", "END", "PAT")


def codigo_de_clave(clave: str) -> str:
    """Traduce una clave del motor ("liquidez_corriente") a su código de catálogo."""
    codigo = clave.upper()
    if codigo not in CATALOGO_INDICADORES:
        raise KeyError(f"Indicador sin código en el catálogo: {clave}")
    return codigo
