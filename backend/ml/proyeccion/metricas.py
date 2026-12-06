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
