"""Cierre del año fiscal inferido de "Resultados de la Gestión".

La cuenta es acumulada desde el inicio del año fiscal, que cambia según la
empresa. No se asume por tipo de empresa: se infiere del trimestre en que el
acumulado se reinicia.

Estadístico de reinicio del trimestre t (A = acumulado):
    s_t = |A_t| - |A_t - A_{t-1}|
Si en t empieza un año fiscal, A_t es solo la utilidad de un trimestre y la
caída respecto de A_{t-1} es grande: s_t < 0. Si no, A_t arrastra los
trimestres previos y el cambio es una sola utilidad trimestral: s_t > 0.

Votos: en cada año calendario con las 4 transiciones observadas (T4 previo ->
T1, T1 -> T2, T2 -> T3, T3 -> T4), vota el trimestre de menor s_t, siempre que
sea negativo (si no, el año no muestra reinicio y no vota).

Regla de confianza (fijada antes de mirar resultados de la red): el cierre es
confiable si hay al menos 2 votos y el trimestre más votado reúne al menos
2/3 de ellos. Solo se usan datos hasta el corte (el origen del pronóstico).
"""
from collections import Counter
from dataclasses import dataclass, field

import numpy as np

from .datos import indice_trimestre, trimestre_de_indice

MINIMO_VOTOS = 2
PROPORCION_MINIMA = 2 / 3


@dataclass(frozen=True)
class Cierre:
    trimestre_reinicio: int  # trimestre calendario en que empieza el año fiscal (1..4); 0 si no hay votos
    confiable: bool
    n_votos: int
    apoyo: float  # proporción de votos del trimestre elegido
    votos: dict = field(default_factory=dict, compare=True, hash=False)

    @property
    def mes_cierre(self):
        """Mes en que termina el año fiscal: reinicio en T1 -> diciembre, T2 -> marzo..."""
        if self.trimestre_reinicio == 0:
            return None
        return 12 if self.trimestre_reinicio == 1 else 3 * (self.trimestre_reinicio - 1)


def estadistico_reinicio(acumulado, anterior):
    return abs(acumulado) - abs(acumulado - anterior)


def _valor(serie, indice):
    valor = serie.get(indice)
    if valor is None or not np.isfinite(valor):
        return None
    return float(valor)


def votos_reinicio(serie, hasta):
    """`serie`: {índice de trimestre: acumulado}. Devuelve {gestión: trimestre votado}."""
    indices = [i for i in serie if i <= hasta and _valor(serie, i) is not None]
    if not indices:
        return {}
    votos = {}
    gestiones = range(trimestre_de_indice(min(indices))[0], trimestre_de_indice(max(indices))[0] + 1)
    for gestion in gestiones:
        estadisticos = {}
        for trimestre in range(1, 5):
            t = indice_trimestre(gestion, trimestre)
            actual, anterior = _valor(serie, t), _valor(serie, t - 1)
            if t > hasta or actual is None or anterior is None:
                break
            estadisticos[trimestre] = estadistico_reinicio(actual, anterior)
        if len(estadisticos) < 4:
            continue
        elegido = min(estadisticos, key=lambda q: (estadisticos[q], q))
        if estadisticos[elegido] < 0:
            votos[gestion] = elegido
    return votos


def decidir_cierre(votos):
    if not votos:
        return Cierre(trimestre_reinicio=0, confiable=False, n_votos=0, apoyo=0.0, votos={})
    conteo = Counter(votos.values())
    trimestre, cantidad = max(conteo.items(), key=lambda par: (par[1], -par[0]))
    apoyo = cantidad / len(votos)
    confiable = len(votos) >= MINIMO_VOTOS and apoyo >= PROPORCION_MINIMA - 1e-12
    return Cierre(trimestre_reinicio=int(trimestre), confiable=bool(confiable), n_votos=len(votos),
                  apoyo=float(apoyo), votos=dict(votos))


def inferir_cierre(serie, hasta):
    return decidir_cierre(votos_reinicio(serie, hasta))


def utilidad_trimestral(serie, trimestre_reinicio):
    """Desacumula: en el trimestre de reinicio la utilidad es el acumulado; en
    los demás, A_t - A_{t-1} (si falta A_{t-1}, no hay utilidad)."""
    utilidad = {}
    for t in sorted(serie):
        actual = _valor(serie, t)
        if actual is None:
            continue
        if trimestre_de_indice(t)[1] == trimestre_reinicio:
            utilidad[t] = actual
            continue
        anterior = _valor(serie, t - 1)
        if anterior is not None:
            utilidad[t] = actual - anterior
    return utilidad


def posicion_fiscal(indice, trimestre_reinicio):
    """Trimestre del año fiscal (1..4) al que pertenece el trimestre `indice`."""
    return (trimestre_de_indice(indice)[1] - trimestre_reinicio) % 4 + 1
