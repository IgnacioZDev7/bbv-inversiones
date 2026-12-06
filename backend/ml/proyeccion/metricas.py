"""Métricas de error (MAE y sMAPE; no se usa MAPE) y veredicto del criterio
fijado en docs/ml/criterio_aceptacion.md."""
import numpy as np

REFERENCIAS_CRITERIO = ("naive", "naive_estacional", "promedio_4")


def mae(real, pred):
    real, pred = np.asarray(real, float), np.asarray(pred, float)
    if real.size == 0:
        return float("nan")
    return float(np.mean(np.abs(real - pred)))


def smape(real, pred):
    """sMAPE en %: 100 * media(2|r - p| / (|r| + |p|)); 0/0 cuenta como 0."""
    real, pred = np.asarray(real, float), np.asarray(pred, float)
    if real.size == 0:
        return float("nan")
    denominador = np.abs(real) + np.abs(pred)
    with np.errstate(divide="ignore", invalid="ignore"):
        terminos = np.where(denominador > 0, 2 * np.abs(real - pred) / denominador, 0.0)
    return float(100 * np.mean(terminos))


def veredicto(mae_h1, principal, robustez, red="red", referencias=REFERENCIAS_CRITERIO):
    """`mae_h1[origen][modelo]` = MAE de la variación en h=1, promedio de las
    3 variables. La red gana un origen si su MAE es estrictamente menor que el
    de la mejor referencia. Cumple si gana el principal y al menos 2 de 3."""
    detalle = {}
    for origen in [principal, *robustez]:
        valores = mae_h1[origen]
        mejor = min(referencias, key=lambda r: valores[r])
        detalle[origen] = {
            "mae_red": valores[red],
            "mejor_referencia": mejor,
            "mae_mejor_referencia": valores[mejor],
            "mejora": bool(valores[red] < valores[mejor]),
        }
    ganados = sum(detalle[o]["mejora"] for o in robustez)
    cumple = detalle[principal]["mejora"] and ganados >= 2
    return {
        "cumple": bool(cumple),
        "principal": principal,
        "gana_principal": detalle[principal]["mejora"],
        "robustez_ganados": int(ganados),
        "robustez_total": len(robustez),
        "detalle": detalle,
    }


# ---------------------------------------------------------------------------
# Criterio 2 (docs/ml/criterio_aceptacion_v2.md)
# ---------------------------------------------------------------------------

ORIGEN_PRINCIPAL_CRITERIO2 = "2025-T4"
REPLICAS_BOOTSTRAP = 10_000
SEMILLA_BOOTSTRAP = 20261206
NIVEL_IC = 0.95


def horizontes_criterio2(origen):
    """1..3 en el origen principal (2026-T4 no está publicado); 1..4 en robustez."""
    return (1, 2, 3) if origen == ORIGEN_PRINCIPAL_CRITERIO2 else (1, 2, 3, 4)


def _en_horizontes(pares, horizontes):
    return np.isin(pares["h"], list(horizontes))


def mae_criterio2(pares, modelo, horizontes):
    """Promedio, sobre las celdas (h, variable) con pares, del MAE de la
    variación logarítmica. `pares` viene de evaluacion.pares_variacion."""
    valores = []
    for h in horizontes:
        for v in sorted(set(pares["variable"].tolist())):
            celda = (pares["h"] == h) & (pares["variable"] == v)
            if celda.any():
                valores.append(mae(pares["real"][celda], pares["pred"][modelo][celda]))
    return float(np.mean(valores)) if valores else float("nan")


def mejor_referencia(pares, horizontes, referencias=REFERENCIAS_CRITERIO):
    return min(referencias, key=lambda r: mae_criterio2(pares, r, horizontes))


def errores_absolutos(pares, modelo, horizontes):
    seleccion = _en_horizontes(pares, horizontes)
    return np.abs(pares["real"][seleccion] - pares["pred"][modelo][seleccion]), pares["empresa"][seleccion]


def sumas_por_empresa(empresas, error_red, error_ref):
    """Cada empresa arrastra todos sus pares (de todos los orígenes)."""
    nombres = sorted(set(np.asarray(empresas).tolist()))
    posicion = {e: k for k, e in enumerate(nombres)}
    indices = np.array([posicion[e] for e in empresas])
    return {
        "empresas": nombres,
        "red": np.bincount(indices, weights=error_red, minlength=len(nombres)),
        "ref": np.bincount(indices, weights=error_ref, minlength=len(nombres)),
        "n": np.bincount(indices, minlength=len(nombres)),
    }


def diferencia_replica(sumas, indices):
    """MAE(red) - MAE(referencia) sobre el conjunto agregado de los pares de
    las empresas `indices` (con repetición)."""
    indices = np.asarray(indices)
    total = sumas["n"][indices].sum(axis=-1)
    return (sumas["red"][indices].sum(axis=-1) - sumas["ref"][indices].sum(axis=-1)) / total


def intervalo_percentiles(diferencias, nivel=NIVEL_IC):
    cola = 100 * (1 - nivel) / 2
    inferior, superior = np.percentile(diferencias, [cola, 100 - cola])
    return float(inferior), float(superior)


def bootstrap_pareado_por_empresa(empresas, error_red, error_ref, replicas=REPLICAS_BOOTSTRAP,
                                  semilla=SEMILLA_BOOTSTRAP, nivel=NIVEL_IC):
    """Remuestrea empresas con reposición; en cada réplica recalcula la
    diferencia de MAE sobre los pares agregados. IC por percentiles."""
    sumas = sumas_por_empresa(empresas, np.asarray(error_red, float), np.asarray(error_ref, float))
    n_empresas = len(sumas["empresas"])
    generador = np.random.default_rng(semilla)
    indices = generador.integers(0, n_empresas, size=(replicas, n_empresas))
    diferencias = diferencia_replica(sumas, indices)
    inferior, superior = intervalo_percentiles(diferencias, nivel)
    return {
        "diferencia": float(diferencia_replica(sumas, np.arange(n_empresas))),
        "media_replicas": float(np.mean(diferencias)),
        "ic_inferior": inferior,
        "ic_superior": superior,
        "nivel": nivel,
        "replicas": int(replicas),
        "semilla": int(semilla),
        "n_empresas": int(n_empresas),
        "n_pares": int(sumas["n"].sum()),
        "mae_red": float(sumas["red"].sum() / sumas["n"].sum()),
        "mae_referencia": float(sumas["ref"].sum() / sumas["n"].sum()),
    }


def veredicto_criterio2(mae_por_origen, principal, robustez, bootstrap, red="red",
                        referencias=REFERENCIAS_CRITERIO):
    """`mae_por_origen[origen][modelo]` con la métrica del criterio 2. La red
    gana un origen si su MAE es estrictamente menor que el de la mejor
    referencia. Cumple si gana el principal, al menos 2 de 3 de robustez y el
    IC 95 % del bootstrap queda completamente debajo de 0."""
    base = veredicto(mae_por_origen, principal, robustez, red=red, referencias=referencias)
    significativo = bool(bootstrap["ic_superior"] < 0)
    return {
        **base,
        "cumple": bool(base["cumple"] and significativo),
        "significativo": significativo,
        "bootstrap": bootstrap,
    }
