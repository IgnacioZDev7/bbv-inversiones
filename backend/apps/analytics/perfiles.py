"""Perfiles de inversión de las empresas: análisis informativo, no recomendación.

El puntaje base (metodología de salud financiera, 0-100) satura: muchas empresas
llegan a 100 porque superan todos los umbrales. Para que discrimine, se combina
con la posición de la empresa frente a su sector:

- percentil sectorial = promedio, por indicador, de la fracción de pares del
  mismo sector a los que supera (liquidez, solvencia y crecimiento: más es mejor;
  endeudamiento: menos es mejor);
- puntaje = 50 % base + 50 % percentil, si el sector tiene al menos
  MINIMO_PARES empresas con datos;
- entidades financieras (bancos, cooperativas, titularizadoras, fondos, seguros):
  su balance no tiene activo/pasivo corriente ni comparte los umbrales de las
  empresas comerciales, así que su puntaje es solo el percentil dentro de su
  propio sector;
- sin pares suficientes se usa el puntaje base y se avisa que la comparación es
  limitada.
"""
from django.core.cache import cache
from django.db.models import Count, Max

from apps.analytics.services import calculate_financial_health_score
from apps.financials.models import Empresa, ReporteFinanciero

MINIMO_PARES = 3
PESO_BASE = 0.5

# Más alto es mejor, salvo endeudamiento.
INDICADORES = [("liquidez", True), ("endeudamiento", False), ("crecimiento", True), ("solvencia", True)]

PALABRAS_FINANCIERAS = (
    "banco", "cooperativ", "titulariz", "fondo", "seguro", "financier", "patrimonios autónomos",
)

# Puntaje mínimo de cada categoría, de mayor a menor.
CATEGORIAS = [
    (80, "Perfil sólido"),
    (60, "Favorable"),
    (40, "Neutral"),
    (20, "Precaución"),
    (0, "Riesgo alto"),
]

AVISO = ("Análisis informativo basado en estados financieros publicados. "
         "No constituye recomendación de inversión.")


def es_sector_financiero(nombre_sector):
    nombre = (nombre_sector or "").lower()
    return any(palabra in nombre for palabra in PALABRAS_FINANCIERAS)


def categoria(puntaje):
    for minimo, etiqueta in CATEGORIAS:
        if puntaje >= minimo:
            return etiqueta
    return CATEGORIAS[-1][1]


def _numero(datos, clave):
    try:
        valor = float((datos or {}).get(clave))
    except (TypeError, ValueError):
        return None
    return valor


def indicadores_de(ultimo, anterior=None):
    """Ratios del último balance procesado (None si falta el dato)."""
    ac, pc = _numero(ultimo, "total_activo_corriente"), _numero(ultimo, "total_pasivo_corriente")
    activo, pasivo = _numero(ultimo, "total_activo"), _numero(ultimo, "total_pasivo")
    patrimonio = _numero(ultimo, "total_patrimonio")
    previo = _numero(anterior, "total_patrimonio") if anterior else None
    return {
        "liquidez": ac / pc if ac is not None and pc and pc > 0 else None,
        "endeudamiento": pasivo / activo if pasivo is not None and activo and activo > 0 else None,
        "solvencia": activo / pasivo if activo is not None and pasivo and pasivo > 0 else None,
        "crecimiento": (patrimonio - previo) / abs(previo) if patrimonio is not None and previo else None,
        "patrimonio": patrimonio,
        "activo": activo,
    }


def _fraccion_superada(valor, otros, mayor_es_mejor):
    """Fracción de pares a los que supera (empates cuentan medio)."""
    if not otros:
        return None
    mejores = sum(1 for o in otros if (valor > o if mayor_es_mejor else valor < o))
    empates = sum(1 for o in otros if o == valor)
    return (mejores + 0.5 * empates) / len(otros)


def percentil_sectorial(fila, pares):
    """Promedio por indicador de la fracción de pares superados, de 0 a 100."""
    fracciones = []
    for clave, mayor_es_mejor in INDICADORES:
        valor = fila["indicadores"][clave]
        if valor is None:
            continue
        otros = [p["indicadores"][clave] for p in pares if p["indicadores"][clave] is not None]
        fraccion = _fraccion_superada(valor, otros, mayor_es_mejor)
        if fraccion is not None:
            fracciones.append(fraccion)
    return round(100 * sum(fracciones) / len(fracciones)) if fracciones else None


def _justificacion(ind, financiera):
    if not financiera and ind["liquidez"] is not None and ind["liquidez"] < 1:
        return "Liquidez por debajo de 1: el activo corriente no cubre el pasivo de corto plazo."
    if ind["endeudamiento"] is not None and ind["endeudamiento"] > (0.92 if financiera else 0.7):
        return "Endeudamiento alto respecto al activo total."
    if ind["crecimiento"] is not None and ind["crecimiento"] < -0.1:
        return "El patrimonio cayó más de 10 % frente al trimestre anterior."
    if ind["crecimiento"] is not None and ind["crecimiento"] > 0.05:
        return "El patrimonio crece frente al trimestre anterior."
    return "Indicadores estables en el último periodo publicado."


def _calcular():
    reportes = (
        ReporteFinanciero.objects.filter(estado_procesamiento="PROCESADO", empresa__activa=True)
        .select_related("empresa__sector")
        .only("empresa", "gestion", "trimestre", "datos_extraidos_json",
              "empresa__nombre", "empresa__codigo_bbv", "empresa__sector__nombre", "empresa__sector_id")
        .order_by("empresa_id", "-gestion", "-trimestre")
    )
    por_empresa = {}
    for reporte in reportes:
        lista = por_empresa.setdefault(reporte.empresa_id, [])
        if len(lista) < 2:
            lista.append(reporte)

    filas = []
    for ultimos in por_empresa.values():
        ultimo = ultimos[0]
        anterior = ultimos[1] if len(ultimos) > 1 else None
        ind = indicadores_de(ultimo.datos_extraidos_json, anterior.datos_extraidos_json if anterior else None)
        if ind["endeudamiento"] is None and ind["liquidez"] is None:
            continue  # sin balance utilizable
        empresa = ultimo.empresa
        sector = empresa.sector
        filas.append({
            "id_empresa": empresa.id_empresa,
            "nombre": empresa.nombre,
            "codigo_bbv": empresa.codigo_bbv,
            "sector": sector.pk if sector else None,
            "sector_nombre": sector.nombre if sector else "",
            "financiera": es_sector_financiero(sector.nombre if sector else ""),
            "periodo": f"{ultimo.gestion}-T{ultimo.trimestre}",
            "indicadores": ind,
            "puntaje_base": calculate_financial_health_score(
                ind["liquidez"], ind["endeudamiento"], ind["crecimiento"] or 0, ind["solvencia"]
            ),
        })

    for fila in filas:
        pares = [p for p in filas if p["sector"] == fila["sector"] and p is not fila]
        percentil = percentil_sectorial(fila, pares) if len(pares) + 1 >= MINIMO_PARES else None
        if percentil is None:
            puntaje = fila["puntaje_base"]
            comparacion = "Sin pares suficientes en el sector: puntaje de salud sin ajuste sectorial."
        elif fila["financiera"]:
            puntaje = percentil
            comparacion = "Entidad financiera: comparada solo contra su propio sector."
        else:
            puntaje = round(PESO_BASE * fila["puntaje_base"] + (1 - PESO_BASE) * percentil)
            comparacion = f"Comparada contra {len(pares)} empresas de su sector."
        fila.update({
            "percentil_sector": percentil,
            "pares_sector": len(pares),
            "puntaje": puntaje,
            "categoria": categoria(puntaje),
            "comparacion": comparacion,
            "justificacion": _justificacion(fila["indicadores"], fila["financiera"]),
        })

    filas.sort(key=lambda f: (-f["puntaje"], f["nombre"]))
    return filas


def _clave_cache():
    resumen = ReporteFinanciero.objects.filter(estado_procesamiento="PROCESADO").aggregate(
        n=Count("id_reporte"), ultima=Max("updated_at")
    )
    empresas = Empresa.objects.filter(activa=True).aggregate(n=Count("id_empresa"), ultima=Max("updated_at"))
    return f"perfiles-inversion:v1:{resumen['n']}:{resumen['ultima']}:{empresas['n']}:{empresas['ultima']}"


def perfiles_inversion():
    """Perfiles de todas las empresas activas con balance procesado (cacheado)."""
    clave = _clave_cache()
    perfiles = cache.get(clave)
    if perfiles is None:
        perfiles = _calcular()
        cache.set(clave, perfiles, 60 * 30)
    return {
        "aviso": AVISO,
        "categorias": [etiqueta for _, etiqueta in CATEGORIAS],
        "perfiles": perfiles,
    }
