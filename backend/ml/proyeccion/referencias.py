"""Modelos de referencia, todos en el espacio de la variación logarítmica.

Reciben `ultimas`: matriz (4, 3) con las variaciones de O-3..O (en ese orden).
Si falta un dato que la referencia necesita, la predicción queda en NaN (no
se rellena); la evaluación descarta ese par para todos los modelos.
"""
import numpy as np


def naive(ultimas, horizonte):
    """Nivel = último valor del origen, es decir variación 0 en cada paso."""
    return np.zeros((horizonte, np.asarray(ultimas).shape[1]))


def naive_estacional(ultimas, horizonte):
    """La variación de O+h es la del mismo trimestre del año anterior (O+h-4);
    más allá de un año se repite el ciclo."""
    ultimas = np.asarray(ultimas, float)
    return np.stack([ultimas[(h - 1) % 4] for h in range(1, horizonte + 1)])


def promedio_ultimas(ultimas, horizonte):
    """Variación constante = promedio de las últimas 4 (exige las 4)."""
    ultimas = np.asarray(ultimas, float)
    promedio = np.where(np.all(np.isfinite(ultimas), axis=0), np.mean(ultimas, axis=0), np.nan)
    return np.tile(promedio, (horizonte, 1))


def niveles_desde_variaciones(nivel_origen, variaciones):
    """Encadena las variaciones desde el nivel del origen: x_O * exp(suma)."""
    return np.asarray(nivel_origen, float) * np.exp(np.cumsum(np.asarray(variaciones, float), axis=0))


REFERENCIAS = {
    "naive": naive,
    "naive_estacional": naive_estacional,
    "promedio_4": promedio_ultimas,
}
