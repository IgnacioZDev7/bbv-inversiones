"""Datos de la proyección: snapshot de reportes procesados, universo de
empresas y panel de niveles y variaciones logarítmicas trimestrales.

Reglas (ver docs/ml/criterio_aceptacion.md):
- Solo entran reportes en estado PROCESADO; el resto o los faltantes son huecos.
- Se excluyen BIT (titularizadora) y CJN (cooperativa).
- AGU y MSC entrenan con su historia, pero no se evalúan en 2026.
- Variación = log(x_t / x_{t-1}); si x_t o x_{t-1} es <= 0 o falta, no existe.
"""
import hashlib
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

VARIABLES = ("activo", "pasivo", "patrimonio")
CAMPOS_JSON = {"activo": "total_activo", "pasivo": "total_pasivo", "patrimonio": "total_patrimonio"}
COLUMNAS_SNAPSHOT = ["empresa", "sector", "gestion", "trimestre", *VARIABLES]

EXCLUIDAS = frozenset({"BIT", "CJN"})
NO_EVALUADAS_2026 = frozenset({"AGU", "MSC"})


# ---------------------------------------------------------------------------
# Trimestres como índices enteros consecutivos
# ---------------------------------------------------------------------------

def indice_trimestre(gestion, trimestre):
    return int(gestion) * 4 + int(trimestre) - 1


def trimestre_de_indice(indice):
    return indice // 4, indice % 4 + 1


def etiqueta(indice):
    gestion, trimestre = trimestre_de_indice(indice)
    return f"{gestion}-T{trimestre}"


def parsear_trimestre(texto):
    gestion, trimestre = texto.upper().split("-T")
    return indice_trimestre(int(gestion), int(trimestre))


# ---------------------------------------------------------------------------
# Universo
# ---------------------------------------------------------------------------

def filtrar_universo(df):
    return df[~df["empresa"].isin(EXCLUIDAS)].reset_index(drop=True)


def es_evaluable(empresa, indice):
    if empresa in EXCLUIDAS:
        return False
    gestion, _ = trimestre_de_indice(indice)
    return not (empresa in NO_EVALUADAS_2026 and gestion >= 2026)


# ---------------------------------------------------------------------------
# Snapshot (CSV canónico + hash SHA-256)
# ---------------------------------------------------------------------------

def extraer_snapshot():
    """Lee de la BD (solo lectura) los totales de los reportes PROCESADOS."""
    from apps.financials.models import ReporteFinanciero

    reportes = (
        ReporteFinanciero.objects.filter(estado_procesamiento="PROCESADO", trimestre__isnull=False)
        .select_related("empresa__sector")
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
        filas.append(fila)
    return pd.DataFrame(filas, columns=COLUMNAS_SNAPSHOT)


def _canonico(df):
    df = df[COLUMNAS_SNAPSHOT].sort_values(["empresa", "gestion", "trimestre"]).reset_index(drop=True)
    df["gestion"] = df["gestion"].astype(int)
    df["trimestre"] = df["trimestre"].astype(int)
    return df


def hash_archivo(ruta):
    return hashlib.sha256(Path(ruta).read_bytes()).hexdigest()


def guardar_snapshot(df, ruta):
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    texto = _canonico(df).to_csv(index=False, lineterminator="\n")
    ruta.write_bytes(texto.encode("utf-8"))
    return hash_archivo(ruta)


def cargar_snapshot(ruta):
    df = pd.read_csv(ruta, encoding="utf-8")
    return _canonico(df), hash_archivo(ruta)


# ---------------------------------------------------------------------------
# Panel empresa x trimestre x variable
# ---------------------------------------------------------------------------

@dataclass
class Panel:
    empresas: list
    sector_de_empresa: list
    sectores: list
    indice_inicial: int
    niveles: np.ndarray  # (E, T, 3), NaN en huecos; miles de Bs
    variaciones: np.ndarray  # (E, T, 3), NaN donde la variación no existe

    @property
    def indice_final(self):
        return self.indice_inicial + self.niveles.shape[1] - 1

    def posicion(self, indice):
        return int(indice) - self.indice_inicial

    def fila(self, empresa):
        return self.empresas.index(empresa)

    def codigo_sector(self, fila_empresa):
        return self.sectores.index(self.sector_de_empresa[fila_empresa])


def calcular_variaciones(niveles):
    variaciones = np.full(niveles.shape, np.nan)
    anterior, actual = niveles[:, :-1, :], niveles[:, 1:, :]
    validas = np.isfinite(anterior) & np.isfinite(actual) & (anterior > 0) & (actual > 0)
    with np.errstate(divide="ignore", invalid="ignore"):
        variaciones[:, 1:, :] = np.where(validas, np.log(actual / anterior), np.nan)
    return variaciones


def construir_panel(df):
    df = _canonico(df)
    empresas = sorted(df["empresa"].unique())
    sector_de_empresa = [df.loc[df["empresa"] == e, "sector"].iloc[-1] for e in empresas]
    indices = [indice_trimestre(g, t) for g, t in zip(df["gestion"], df["trimestre"])]
    inicial, final = min(indices), max(indices)
    niveles = np.full((len(empresas), final - inicial + 1, len(VARIABLES)), np.nan)
    filas = {e: k for k, e in enumerate(empresas)}
    for (_, registro), indice in zip(df.iterrows(), indices):
        niveles[filas[registro["empresa"]], indice - inicial, :] = [registro[v] for v in VARIABLES]
    return Panel(
        empresas=empresas,
        sector_de_empresa=sector_de_empresa,
        sectores=sorted(set(sector_de_empresa)),
        indice_inicial=inicial,
        niveles=niveles,
        variaciones=calcular_variaciones(niveles),
    )


def contar_variaciones_no_positivas(panel):
    """Variaciones que no existen porque un nivel (actual o anterior) es <= 0."""
    niveles = panel.niveles
    anterior, actual = niveles[:, :-1, :], niveles[:, 1:, :]
    presentes = np.isfinite(anterior) & np.isfinite(actual)
    no_positivas = presentes & ((anterior <= 0) | (actual <= 0))
    return {v: int(no_positivas[:, :, k].sum()) for k, v in enumerate(VARIABLES)}


def contar_huecos(panel):
    """Trimestres faltantes dentro de la vida observada de cada empresa."""
    presentes = np.isfinite(panel.niveles[:, :, 0])
    huecos = 0
    for fila in presentes:
        posiciones = np.flatnonzero(fila)
        if len(posiciones):
            huecos += int((~fila[posiciones[0]:posiciones[-1] + 1]).sum())
    return huecos
