"""Criterio 2 sobre los backtests: métrica por origen, mejor referencia por
origen y bootstrap pareado por empresa con todos los orígenes juntos
(docs/ml/criterio_aceptacion_v2.md)."""
import numpy as np

from . import metricas

MODELOS = ("red", *metricas.REFERENCIAS_CRITERIO)


def claves(pares):
    return set(zip(pares["empresa"].tolist(), pares["h"].tolist(), pares["variable"].tolist()))


def filtrar_pares(pares, conjunto):
    mascara = np.array([c in conjunto for c in zip(pares["empresa"].tolist(), pares["h"].tolist(),
                                                     pares["variable"].tolist())], dtype=bool)
    if mascara.size == 0:
        mascara = np.zeros(0, dtype=bool)
    return {
        "empresa": pares["empresa"][mascara], "h": pares["h"][mascara],
        "variable": pares["variable"][mascara], "real": pares["real"][mascara],
        "pred": {m: p[mascara] for m, p in pares["pred"].items()},
    }


def evaluar(pares_por_origen, principal, robustez, replicas=metricas.REPLICAS_BOOTSTRAP,
            semilla=metricas.SEMILLA_BOOTSTRAP):
    """`pares_por_origen[etiqueta]` = salida de evaluacion.pares_variacion con
    la red y las 3 referencias."""
    mae, mejor, errores_red, errores_ref, empresas, n_pares = {}, {}, [], [], [], {}
    for origen in [principal, *robustez]:
        pares = pares_por_origen[origen]
        horizontes = metricas.horizontes_criterio2(origen)
        mae[origen] = {m: metricas.mae_criterio2(pares, m, horizontes) for m in MODELOS}
        mejor[origen] = min(metricas.REFERENCIAS_CRITERIO, key=lambda r: mae[origen][r])
        error_red, quien = metricas.errores_absolutos(pares, "red", horizontes)
        error_ref, _ = metricas.errores_absolutos(pares, mejor[origen], horizontes)
        errores_red.append(error_red)
        errores_ref.append(error_ref)
        empresas.append(quien)
        n_pares[origen] = int(len(error_red))
    bootstrap = metricas.bootstrap_pareado_por_empresa(
        np.concatenate(empresas), np.concatenate(errores_red), np.concatenate(errores_ref),
        replicas=replicas, semilla=semilla,
    )
    return {
        "mae": mae,
        "n_pares": n_pares,
        "bootstrap": bootstrap,
        "veredicto": metricas.veredicto_criterio2(mae, principal, list(robustez), bootstrap),
    }
