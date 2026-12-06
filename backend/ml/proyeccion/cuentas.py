"""Cuentas puntuales del balance para la red v2 y su snapshot.

Los códigos de cuenta cambian de longitud según la época del PDF. Verificado
en la BD (reportes PROCESADOS, sin BIT ni CJN):
- 5 dígitos: reportes de 2013 a 2023;
- 7 dígitos: reportes desde 2024;
- 3 dígitos: solo BIT (excluida del universo);
- 4 dígitos: solo MSC 2025-T2 (plan de cuentas del sector público, sin
  equivalencia: "Disponible", "Deuda Pública", "Resultados").

Una cuenta se toma solo si coinciden el código del esquema Y el nombre
normalizado. Si la cuenta no figura en el reporte, vale 0 cuando las cuentas
listadas suman los totales (el reporte está completo); si no, queda sin dato.

Las deudas bancarias se guardan en el snapshot, pero la red v2 no las usa:
aunque código y nombre coinciden entre esquemas, el contenido no. En 5
dígitos algunas empresas (TDE, NIB, EPE, FBF) registraban en "Deudas
Bancarias y Financieras" también sus emisiones de valores, que en 7 dígitos
van a "Deudas por Emisión de Valores" (2030000 y 2110000). Ver el informe
docs/ml/informe_red_neuronal_v2.md.
"""
import re
import unicodedata
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

from .datos import CAMPOS_JSON, VARIABLES, hash_archivo

# campo -> {largo del código: código}
EQUIVALENCIAS = {
    "resultados_gestion": {5: "39000", 7: "3090000"},
    "disponibilidades": {5: "11100", 7: "1010000"},
    "deudas_bancarias_cp": {5: "21200", 7: "2020000"},
    "deudas_bancarias_lp": {5: "22200", 7: "2100000"},
}
# Raíces que deben aparecer en el nombre normalizado (cada una como prefijo de
# alguna palabra). Toleran tildes, mayúsculas y erratas de origen como
# "Finanieras".
RAICES_NOMBRE = {
    "resultados_gestion": ("resultado", "gestion"),
    "disponibilidades": ("disponibilidad",),
    "deudas_bancarias_cp": ("deuda", "bancari", "corto"),
    "deudas_bancarias_lp": ("deuda", "bancari", "largo"),
}
CAMPOS_CUENTAS = tuple(EQUIVALENCIAS)
COLUMNAS_SNAPSHOT_V2 = [
    "empresa", "sector", "gestion", "trimestre", *VARIABLES,
    "esquema", "cuentas_completas", *CAMPOS_CUENTAS,
]

# Tolerancia para decidir que las cuentas listadas suman los totales: 5 mil Bs
# más 0,1 % del total (absorbe redondeos de 1 a 3 mil Bs; no absorbe cuentas
# faltantes, que en los datos son del 1 % o más).
TOLERANCIA_ABSOLUTA = 5.0
TOLERANCIA_RELATIVA = 0.001


def palabras(texto):
    texto = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z]+", " ", texto).split()


def coincide_nombre(nombre, campo):
    lista = palabras(nombre)
    return all(any(p.startswith(raiz) for p in lista) for raiz in RAICES_NOMBRE[campo])


def esquema(codigos):
    """Largo dominante de los códigos del reporte (empate: el más largo)."""
    conteo = Counter(len(str(c)) for c in codigos)
    if not conteo:
        return 0
    return max(conteo, key=lambda largo: (conteo[largo], largo))


def _cuadra(suma, total):
    if total is None or not np.isfinite(total):
        return False
    return abs(suma - total) <= TOLERANCIA_ABSOLUTA + TOLERANCIA_RELATIVA * abs(total)


def cuentas_completas(cuentas, activo, pasivo, patrimonio):
    """Las cuentas de clase 1, 2 y 3 suman activo, pasivo y patrimonio."""
    sumas = {"1": 0.0, "2": 0.0, "3": 0.0}
    for codigo, _, valor in cuentas:
        clase = str(codigo)[:1]
        if clase in sumas:
            sumas[clase] += float(valor)
    return _cuadra(sumas["1"], activo) and _cuadra(sumas["2"], pasivo) and _cuadra(sumas["3"], patrimonio)


def mapear_cuentas(cuentas, activo, pasivo, patrimonio):
    """`cuentas`: lista de (código, nombre, valor). Devuelve esquema, marca de
    completitud y el valor de cada campo (NaN si no se puede mapear)."""
    largo = esquema([c for c, _, _ in cuentas])
    completas = cuentas_completas(cuentas, activo, pasivo, patrimonio)
    por_codigo = {str(c): (n, float(v)) for c, n, v in cuentas}
    resultado = {"esquema": largo, "cuentas_completas": int(completas)}
    for campo, codigos in EQUIVALENCIAS.items():
        codigo = codigos.get(largo)
        if codigo is None:
            resultado[campo] = np.nan  # esquema sin equivalencia
        elif codigo in por_codigo:
            nombre, valor = por_codigo[codigo]
            resultado[campo] = valor if coincide_nombre(nombre, campo) else np.nan
        else:
            resultado[campo] = 0.0 if completas else np.nan
    return resultado


# ---------------------------------------------------------------------------
# Snapshot v2 (totales + cuentas mapeadas)
# ---------------------------------------------------------------------------

def extraer_snapshot_cuentas():
    """Lee de la BD (solo lectura) los reportes PROCESADOS con sus cuentas."""
    from apps.financials.models import ReporteFinanciero

    reportes = (
        ReporteFinanciero.objects.filter(estado_procesamiento="PROCESADO", trimestre__isnull=False)
        .select_related("empresa__sector")
        .prefetch_related("cuentas")
        .order_by("empresa__codigo_bbv", "gestion", "trimestre")
    )
    filas = []
    for reporte in reportes:
        totales = reporte.datos_extraidos_json or {}
        fila = {
            "empresa": reporte.empresa.codigo_bbv,
            "sector": reporte.empresa.sector.nombre,
            "gestion": reporte.gestion,
            "trimestre": reporte.trimestre,
        }
        for variable, campo in CAMPOS_JSON.items():
            valor = totales.get(campo)
            fila[variable] = float(valor) if valor is not None else np.nan
        lista = [(c.codigo, c.nombre, float(c.valor)) for c in reporte.cuentas.all()]
        fila.update(mapear_cuentas(lista, fila["activo"], fila["pasivo"], fila["patrimonio"]))
        filas.append(fila)
    return pd.DataFrame(filas, columns=COLUMNAS_SNAPSHOT_V2)


def _canonico(df):
    df = df[COLUMNAS_SNAPSHOT_V2].sort_values(["empresa", "gestion", "trimestre"]).reset_index(drop=True)
    for columna in ("gestion", "trimestre", "esquema", "cuentas_completas"):
        df[columna] = df[columna].astype(int)
    return df


def guardar_snapshot_cuentas(df, ruta):
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    texto = _canonico(df).to_csv(index=False, lineterminator="\n")
    ruta.write_bytes(texto.encode("utf-8"))
    return hash_archivo(ruta)


def cargar_snapshot_cuentas(ruta):
    df = pd.read_csv(ruta, encoding="utf-8")
    return _canonico(df), hash_archivo(ruta)
