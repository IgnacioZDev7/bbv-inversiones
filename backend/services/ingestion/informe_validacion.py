"""Salidas de la validación contable: CSV con todos los hallazgos e informe
markdown en español."""
import csv
from collections import Counter, defaultdict

from services.ingestion.validacion_contable import (
    ACTIVO_NEGATIVO,
    ERROR,
    PATRIMONIO_NEGATIVO,
    REVISION,
    TIPOS,
    VARIACION_ATIPICA,
    etiqueta_periodo,
)

COLUMNAS_CSV = ("empresa", "gestion", "trimestre", "tipo", "severidad", "valor_observado", "detalle")
TOP_EMPRESAS = 10
PEORES_VARIACIONES = 3
TIPOS_DESTACADOS = (ACTIVO_NEGATIVO, PATRIMONIO_NEGATIVO)

ETIQUETAS_PARAMETROS = {
    "tolerancia": "Tolerancia (miles de Bs)",
    "umbral_variacion": "Umbral de variación (± %)",
    "empresa": "Empresa",
}


def escribir_csv(hallazgos, ruta):
    # utf-8-sig para que Excel reconozca los acentos.
    with open(ruta, "w", encoding="utf-8-sig", newline="") as archivo:
        escritor = csv.writer(archivo)
        escritor.writerow(COLUMNAS_CSV)
        for h in hallazgos:
            escritor.writerow(
                [h.empresa, h.gestion, h.trimestre, h.tipo, h.severidad, h.valor_observado, h.detalle]
            )


def contar_por_regla(hallazgos):
    """{(tipo, severidad): cantidad} en el orden de las reglas."""
    conteo = Counter((h.tipo, h.severidad) for h in hallazgos)
    orden = {tipo: indice for indice, tipo in enumerate(TIPOS)}
    return dict(sorted(conteo.items(), key=lambda par: (orden[par[0][0]], par[0][1])))


def _celda(valor):
    texto = "" if valor is None else str(valor)
    return texto.replace("|", "\\|").replace("\n", " ")


def _tabla(encabezados, filas):
    lineas = [
        "| " + " | ".join(encabezados) + " |",
        "|" + "---|" * len(encabezados),
    ]
    lineas += ["| " + " | ".join(_celda(c) for c in fila) + " |" for fila in filas]
    return lineas


def _seccion_parametros(parametros):
    lineas = ["## Parámetros", ""]
    if not parametros:
        return lineas + ["Sin parámetros.", ""]
    for clave, valor in parametros.items():
        lineas.append(f"- {ETIQUETAS_PARAMETROS.get(clave, clave)}: {valor if valor not in (None, '') else 'todas'}")
    return lineas + [""]


def _seccion_totales(hallazgos):
    lineas = ["## Totales por regla y severidad", ""]
    filas = [(tipo, severidad, n) for (tipo, severidad), n in contar_por_regla(hallazgos).items()]
    if not filas:
        return lineas + ["No se encontraron hallazgos.", ""]
    severidades = Counter(h.severidad for h in hallazgos)
    lineas += _tabla(("Regla", "Severidad", "Hallazgos"), filas)
    lineas += [
        "",
        f"Total de hallazgos: {len(hallazgos)} "
        f"({ERROR}: {severidades[ERROR]}, {REVISION}: {severidades[REVISION]}).",
        "",
    ]
    return lineas


def _seccion_empresas(hallazgos):
    lineas = ["## Empresas con más hallazgos", ""]
    por_empresa = defaultdict(Counter)
    for h in hallazgos:
        por_empresa[h.empresa][h.severidad] += 1
    ranking = sorted(por_empresa.items(), key=lambda par: (-sum(par[1].values()), par[0]))[:TOP_EMPRESAS]
    if not ranking:
        return lineas + ["Sin hallazgos.", ""]
    filas = [(empresa, sum(c.values()), c[ERROR], c[REVISION]) for empresa, c in ranking]
    return lineas + _tabla(("Empresa", "Hallazgos", ERROR, REVISION), filas) + [""]


def _seccion_criticos(hallazgos):
    lineas = [
        "## Errores, activos negativos y patrimonios negativos",
        "",
        f"Todos los hallazgos de severidad {ERROR} y de las reglas {', '.join(TIPOS_DESTACADOS)}.",
        "",
    ]
    criticos = [h for h in hallazgos if h.severidad == ERROR or h.tipo in TIPOS_DESTACADOS]
    if not criticos:
        return lineas + ["Ninguno.", ""]
    filas = [
        (h.empresa, etiqueta_periodo(h.gestion, h.trimestre), h.tipo, h.severidad, h.valor_observado, h.detalle)
        for h in criticos
    ]
    return lineas + _tabla(("Empresa", "Periodo", "Regla", "Severidad", "Valor", "Detalle"), filas) + [""]


def _seccion_variaciones(hallazgos):
    lineas = [
        "## Variaciones atípicas por empresa",
        "",
        f"Se muestran los {PEORES_VARIACIONES} casos de mayor variación absoluta de cada empresa.",
        "",
    ]
    por_empresa = defaultdict(list)
    for h in hallazgos:
        if h.tipo == VARIACION_ATIPICA:
            por_empresa[h.empresa].append(h)
    if not por_empresa:
        return lineas + ["Ninguna.", ""]
    for empresa in sorted(por_empresa):
        casos = por_empresa[empresa]
        peores = sorted(casos, key=lambda h: abs(h.valor_observado), reverse=True)[:PEORES_VARIACIONES]
        filas = [(etiqueta_periodo(h.gestion, h.trimestre), f"{h.valor_observado} %", h.detalle) for h in peores]
        lineas += [f"### {empresa} ({len(casos)} variaciones)", ""]
        lineas += _tabla(("Periodo", "Variación", "Detalle"), filas) + [""]
    return lineas


def generar_markdown(hallazgos, parametros, fecha):
    lineas = [
        "# Informe de validación contable",
        "",
        f"Fecha: {fecha:%Y-%m-%d %H:%M}",
        "",
    ]
    lineas += _seccion_parametros(parametros)
    lineas += _seccion_totales(hallazgos)
    lineas += _seccion_empresas(hallazgos)
    lineas += _seccion_criticos(hallazgos)
    lineas += _seccion_variaciones(hallazgos)
    return "\n".join(lineas)


def escribir_markdown(hallazgos, parametros, fecha, ruta):
    with open(ruta, "w", encoding="utf-8") as archivo:
        archivo.write(generar_markdown(hallazgos, parametros, fecha))
