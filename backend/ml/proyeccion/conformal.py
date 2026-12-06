"""Bandas de incertidumbre por split conformal con residuos de varios orígenes.

Residuo (en log, acumulado hasta h) de un par (empresa, variable) con origen C:
    r = log(x_{C+h} / x_C) - suma de las variaciones predichas 1..h
Así, el nivel real cae en la banda [x̂·e^lo, x̂·e^hi] si y solo si lo <= r <= hi.

Para un origen de prueba O se juntan los residuos de los backtests con
orígenes C <= O-4 (su horizonte 4 termina a más tardar en O, así que todos
sus reales ya se conocían en O): nunca de O ni posteriores. Por horizonte y
variable, con cobertura objetivo 1 - α = 80 %, se usan los cuantiles
firmados con la corrección de muestra finita del split conformal:
    lo = k_inf-ésimo menor, k_inf = floor((n + 1) · α/2)
    hi = k_sup-ésimo menor, k_sup = ceil((n + 1) · (1 - α/2))
Cada cola falla con probabilidad <= α/2 si los residuos son intercambiables,
así que la cobertura es >= 80 %. Si n es tan chico que k_inf < 1 o
k_sup > n, el extremo es infinito.
"""
import math

import numpy as np

from . import datos

COBERTURA = 0.80


def cuantiles_conformal(residuos, cobertura=COBERTURA):
    ordenados = np.sort(np.asarray(residuos, float))
    n = len(ordenados)
    alfa = 1 - cobertura
    k_inf = math.floor((n + 1) * alfa / 2 + 1e-9)
    k_sup = math.ceil((n + 1) * (1 - alfa / 2) - 1e-9)
    inferior = float(ordenados[k_inf - 1]) if k_inf >= 1 else -math.inf
    superior = float(ordenados[k_sup - 1]) if k_sup <= n else math.inf
    return inferior, superior


def origenes_calibracion(origen_prueba, disponibles):
    return sorted(c for c in disponibles if c <= origen_prueba - 4)


def residuos_acumulados(panel, origen, prediccion, horizonte):
    """`prediccion`: {fila: (H, 3)} variaciones predichas por la red.
    Devuelve {(h, variable): arreglo de residuos} con los pares evaluables
    (nivel del origen y nivel real > 0, predicciones finitas)."""
    pos = panel.posicion(origen)
    residuos = {(h, v): [] for h in range(1, horizonte + 1) for v in datos.VARIABLES}
    for e, pred in prediccion.items():
        for h in range(1, horizonte + 1):
            if not datos.es_evaluable(panel.empresas[e], origen + h):
                continue
            p = pos + h
            if p >= panel.niveles.shape[1]:
                continue
            for k, variable in enumerate(datos.VARIABLES):
                base, real = panel.niveles[e, pos, k], panel.niveles[e, p, k]
                suma = np.sum(pred[:h, k])
                if not (np.isfinite(base) and np.isfinite(real) and base > 0 and real > 0 and np.isfinite(suma)):
                    continue
                residuos[(h, variable)].append(math.log(real / base) - suma)
    return {celda: np.array(valores) for celda, valores in residuos.items()}


def bandas_para_origen(origen_prueba, residuos_por_origen, horizonte, cobertura=COBERTURA):
    """Bandas con el formato de evaluacion.calcular_bandas ("acumulado" =
    [lo, hi] en log), calibradas solo con orígenes <= O-4."""
    usados = origenes_calibracion(origen_prueba, residuos_por_origen)
    bandas = {}
    for h in range(1, horizonte + 1):
        bandas[str(h)] = {}
        for variable in datos.VARIABLES:
            partes = [residuos_por_origen[c][(h, variable)] for c in usados]
            juntos = np.concatenate(partes) if partes else np.zeros(0)
            bandas[str(h)][variable] = {
                "acumulado": list(cuantiles_conformal(juntos, cobertura)),
                "n": int(len(juntos)),
                "origenes": [datos.etiqueta(c) for c in usados],
            }
    return bandas


def cobertura(real, predicho, banda):
    """Proporción de niveles reales dentro de [predicho·e^lo, predicho·e^hi]."""
    real, predicho = np.asarray(real, float), np.asarray(predicho, float)
    if real.size == 0:
        return float("nan")
    inferior, superior = banda
    dentro = (real >= predicho * np.exp(inferior)) & (real <= predicho * np.exp(superior))
    return float(np.mean(dentro))


def aciertos_por_celda(panel, origen, prediccion, bandas, horizonte):
    """{(h, variable): arreglo booleano}: si el nivel real de cada par cae en
    la banda [x̂·e^lo, x̂·e^hi]. Equivale a lo <= residuo <= hi, sobre los
    mismos pares que `residuos_acumulados`."""
    residuos = residuos_acumulados(panel, origen, prediccion, horizonte)
    aciertos = {}
    for (h, variable), valores in residuos.items():
        inferior, superior = bandas[str(h)][variable]["acumulado"]
        aciertos[(h, variable)] = (valores >= inferior) & (valores <= superior)
    return aciertos


def _resumen(aciertos):
    juntos = np.concatenate(aciertos) if aciertos else np.zeros(0, bool)
    return {"cobertura": float(np.mean(juntos)) if juntos.size else float("nan"), "n": int(juntos.size)}


def resumir_cobertura(aciertos_por_origen):
    """Cobertura (proporción de reales dentro de la banda) por origen y celda,
    por horizonte y variable (todos los orígenes juntos), por variable, por
    origen y global. Todas ponderan por número de pares."""
    celdas = sorted({c for aciertos in aciertos_por_origen.values() for c in aciertos})
    variables = [v for v in datos.VARIABLES if any(c[1] == v for c in celdas)]
    return {
        "por_origen": {
            datos.etiqueta(o): {
                str(h): {v: _resumen([a[(h, v)]]) for (hh, v) in celdas if hh == h and (h, v) in a}
                for h in sorted({c[0] for c in celdas})
            }
            for o, a in sorted(aciertos_por_origen.items())
        },
        "por_horizonte_variable": {
            str(h): {
                v: _resumen([a[(h, v)] for a in aciertos_por_origen.values() if (h, v) in a])
                for (hh, v) in celdas if hh == h
            }
            for h in sorted({c[0] for c in celdas})
        },
        "por_variable": {
            v: _resumen([a[c] for a in aciertos_por_origen.values() for c in a if c[1] == v]) for v in variables
        },
        "por_origen_global": {
            datos.etiqueta(o): _resumen(list(a.values())) for o, a in sorted(aciertos_por_origen.items())
        },
        "global": _resumen([x for a in aciertos_por_origen.values() for x in a.values()]),
    }
