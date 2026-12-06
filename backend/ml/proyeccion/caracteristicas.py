"""Features de la red v2, calculadas para un origen O con datos <= O.

Canales por trimestre (entran como rezagos junto a las 3 variaciones):
- rentabilidad: con cierre fiscal confiable, utilidad trimestral desacumulada
  / patrimonio; con cierre dudoso, Resultados de la Gestión (acumulado) /
  patrimonio.
- cambio_resultado: cambio de Resultados de la Gestión / patrimonio respecto
  del trimestre anterior (necesita solo t y t-1, como la variación).
- disponibilidades: disponibilidades / activo.
Si el patrimonio es <= 0 el cociente no existe (NaN) y la ventana no se arma.
Los valores extremos (patrimonio chico) los contienen el escalado robusto y
el recorte a +-5 de las entradas escaladas.

Las deudas bancarias NO son un canal: el contenido de la cuenta cambia entre
los esquemas de 5 y 7 dígitos (en 5 dígitos algunas empresas incluyen ahí las
emisiones de valores, que en 7 dígitos tienen cuenta propia), así que el
cociente salta en 2024-T1 sin un hecho económico detrás.

Estáticos de cada ventana (dependen del origen):
- posición en el año fiscal del primer trimestre pronosticado (one-hot 4);
  con cierre dudoso, el trimestre calendario;
- marca inferencia_dudosa (1 si el cierre no es confiable).

El cierre se infiere con datos <= O (ver cierres.py): no hay fuga.
"""
from dataclasses import dataclass

import numpy as np

from . import cierres, datos

CANALES = ("rentabilidad", "cambio_resultado", "disponibilidades")
N_ESTATICOS = 5  # posición fiscal (4) + inferencia_dudosa


@dataclass
class PanelV2(datos.Panel):
    canales: np.ndarray = None  # (E, T, K)
    cierres: list = None  # Cierre por fila
    origen: int = None

    def estaticos(self, fila, origen):
        cierre = self.cierres[fila]
        objetivo = origen + 1
        if cierre.confiable:
            posicion = cierres.posicion_fiscal(objetivo, cierre.trimestre_reinicio)
        else:
            posicion = datos.trimestre_de_indice(objetivo)[1]
        vector = np.zeros(N_ESTATICOS)
        vector[posicion - 1] = 1.0
        vector[4] = 0.0 if cierre.confiable else 1.0
        return vector


def _matriz(df, panel, columna):
    matriz = np.full(panel.niveles.shape[:2], np.nan)
    filas = {e: k for k, e in enumerate(panel.empresas)}
    for empresa, gestion, trimestre, valor in zip(df["empresa"], df["gestion"], df["trimestre"], df[columna]):
        matriz[filas[empresa], datos.indice_trimestre(gestion, trimestre) - panel.indice_inicial] = valor
    return matriz


def construir_panel_v2(df, origen):
    base = datos.construir_panel(df)
    activo = base.niveles[:, :, 0]
    patrimonio = base.niveles[:, :, 2]
    resultados = _matriz(df, base, "resultados_gestion")
    disponible = _matriz(df, base, "disponibilidades")
    n_empresas, n_trimestres = activo.shape

    canales = np.full((n_empresas, n_trimestres, len(CANALES)), np.nan)
    lista_cierres = []
    with np.errstate(divide="ignore", invalid="ignore"):
        activo_valido = np.isfinite(activo) & (activo > 0)
        valido = np.isfinite(patrimonio) & (patrimonio > 0)
        resultado_patrimonio = np.where(valido, resultados / patrimonio, np.nan)
        cambio = np.full(activo.shape, np.nan)
        cambio[:, 1:] = resultado_patrimonio[:, 1:] - resultado_patrimonio[:, :-1]
        canales[:, :, 1] = cambio
        canales[:, :, 2] = np.where(activo_valido, disponible / activo, np.nan)

    for e in range(n_empresas):
        serie = {
            base.indice_inicial + p: resultados[e, p]
            for p in range(n_trimestres) if np.isfinite(resultados[e, p])
        }
        cierre = cierres.inferir_cierre(serie, hasta=origen)
        lista_cierres.append(cierre)
        if cierre.confiable:
            utilidad = cierres.utilidad_trimestral(serie, cierre.trimestre_reinicio)
            for indice, valor in utilidad.items():
                p = indice - base.indice_inicial
                if valido[e, p]:
                    canales[e, p, 0] = valor / patrimonio[e, p]
        else:
            canales[e, :, 0] = resultado_patrimonio[e]

    return PanelV2(
        empresas=base.empresas, sector_de_empresa=base.sector_de_empresa, sectores=base.sectores,
        indice_inicial=base.indice_inicial, niveles=base.niveles, variaciones=base.variaciones,
        canales=canales, cierres=lista_cierres, origen=origen,
    )
