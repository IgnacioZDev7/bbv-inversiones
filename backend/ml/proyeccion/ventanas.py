"""Ventanas deslizantes de rezagos y objetivos multi-horizonte.

Una ventana con origen t (último trimestre observado) contiene:
- rezagos: variaciones de t-L+1..t de las 3 variables (todas deben existir,
  así que la ventana no cruza huecos ni valores <= 0);
- objetivos: variaciones de t+1..t+H. El objetivo (h, v) existe solo si la
  cadena t+1..t+h de esa variable no tiene huecos y t+h <= corte; si no, NaN
  (la pérdida lo enmascara).

Red v2: si el panel trae `canales` (E, T, K), la ventana lleva también sus
rezagos (exogenas) y exige que existan, igual que las variaciones; si trae
`estaticos(fila, origen)`, la ventana lleva ese vector. Sin ellos (red v1)
exogenas y estaticos quedan con 0 columnas y nada cambia.
"""
from dataclasses import dataclass, fields

import numpy as np

from .datos import trimestre_de_indice


@dataclass
class Ventanas:
    rezagos: np.ndarray  # (N, L, 3)
    objetivos: np.ndarray  # (N, H, 3), NaN = sin objetivo
    empresa: np.ndarray  # (N,) fila del panel
    sector: np.ndarray  # (N,) posición en panel.sectores
    origen: np.ndarray  # (N,) índice del trimestre de origen
    trimestre_objetivo: np.ndarray  # (N,) trimestre del año (1..4) de origen+1
    exogenas: np.ndarray = None  # (N, L, K) canales exógenos de la red v2
    estaticos: np.ndarray = None  # (N, S) features estáticas de la red v2

    def __post_init__(self):
        n, ventana = self.rezagos.shape[0], self.rezagos.shape[1]
        if self.exogenas is None:
            self.exogenas = np.zeros((n, ventana, 0))
        if self.estaticos is None:
            self.estaticos = np.zeros((n, 0))

    def __len__(self):
        return len(self.origen)

    def subconjunto(self, mascara):
        return Ventanas(**{f.name: getattr(self, f.name)[mascara] for f in fields(self)})


def _vacias(ventana, horizonte, n_canales=0, n_estaticos=0):
    return Ventanas(
        rezagos=np.zeros((0, ventana, 3)), objetivos=np.zeros((0, horizonte, 3)),
        empresa=np.zeros(0, int), sector=np.zeros(0, int), origen=np.zeros(0, int),
        trimestre_objetivo=np.zeros(0, int), exogenas=np.zeros((0, ventana, n_canales)),
        estaticos=np.zeros((0, n_estaticos)),
    )


def construir_ventanas(panel, ventana, horizonte, origen_min=None, origen_max=None,
                       corte_objetivo=None, requiere_objetivo=False, sin_objetivos=False):
    variaciones = panel.variaciones
    canales = getattr(panel, "canales", None)
    estaticos = getattr(panel, "estaticos", None)
    n_canales = 0 if canales is None else canales.shape[2]
    n_estaticos = 0 if estaticos is None or not panel.empresas else len(estaticos(0, panel.indice_inicial))
    n_trimestres = variaciones.shape[1]
    lista = {f.name: [] for f in fields(Ventanas)}
    for e in range(len(panel.empresas)):
        sector = panel.codigo_sector(e)
        for pos in range(ventana - 1, n_trimestres):
            origen = panel.indice_inicial + pos
            if origen_min is not None and origen < origen_min:
                continue
            if origen_max is not None and origen > origen_max:
                continue
            rezagos = variaciones[e, pos - ventana + 1:pos + 1, :]
            if not np.all(np.isfinite(rezagos)):
                continue
            exogenas = np.zeros((ventana, 0)) if canales is None else canales[e, pos - ventana + 1:pos + 1, :]
            if not np.all(np.isfinite(exogenas)):
                continue
            objetivos = np.full((horizonte, 3), np.nan)
            if not sin_objetivos:
                for v in range(3):
                    for h in range(1, horizonte + 1):
                        if pos + h >= n_trimestres:
                            break
                        if corte_objetivo is not None and origen + h > corte_objetivo:
                            break
                        valor = variaciones[e, pos + h, v]
                        if not np.isfinite(valor):
                            break  # la cadena no cruza el hueco
                        objetivos[h - 1, v] = valor
            if requiere_objetivo and not np.any(np.isfinite(objetivos)):
                continue
            lista["rezagos"].append(rezagos.copy())
            lista["objetivos"].append(objetivos)
            lista["empresa"].append(e)
            lista["sector"].append(sector)
            lista["origen"].append(origen)
            lista["trimestre_objetivo"].append(trimestre_de_indice(origen + 1)[1])
            lista["exogenas"].append(exogenas.copy())
            lista["estaticos"].append(np.zeros(0) if estaticos is None else estaticos(e, origen))
    if not lista["origen"]:
        return _vacias(ventana, horizonte, n_canales, n_estaticos)
    return Ventanas(
        rezagos=np.stack(lista["rezagos"]), objetivos=np.stack(lista["objetivos"]),
        empresa=np.array(lista["empresa"]), sector=np.array(lista["sector"]),
        origen=np.array(lista["origen"]), trimestre_objetivo=np.array(lista["trimestre_objetivo"]),
        exogenas=np.stack(lista["exogenas"]), estaticos=np.stack(lista["estaticos"]),
    )


def ventanas_entrenamiento(panel, origen, ventana, horizonte):
    """Todas las ventanas con objetivos hasta el origen (inclusive)."""
    return construir_ventanas(
        panel, ventana, horizonte, origen_max=origen - 1,
        corte_objetivo=origen, requiere_objetivo=True,
    )


def particion_interna(panel, origen, ventana, horizonte):
    """Entrenamiento con objetivos <= O-4; validación con orígenes O-4..O-1 y
    objetivos en O-3..O (los 4 trimestres previos al origen)."""
    corte = origen - 4
    entrenamiento = ventanas_entrenamiento(panel, corte, ventana, horizonte)
    validacion = construir_ventanas(
        panel, ventana, horizonte, origen_min=corte, origen_max=origen - 1,
        corte_objetivo=origen, requiere_objetivo=True,
    )
    return entrenamiento, validacion


def ventanas_pronostico(panel, origen, ventana, horizonte):
    """Una ventana por empresa con origen exacto; sin objetivos (no hay fuga)."""
    return construir_ventanas(
        panel, ventana, horizonte, origen_min=origen, origen_max=origen, sin_objetivos=True,
    )
