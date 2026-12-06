"""Pruebas de las piezas del pipeline del experimento 2 que no entrenan redes:
verificación del mapeo entre esquemas, comparación de experimentos sobre la
intersección de pares y control de reproducción del experimento 1."""
import json

import numpy as np
import pandas as pd
import pytest

from ml.proyeccion import pipeline_v2


def _fila(empresa, gestion, trimestre, deuda, disponible, activo=100.0):
    return {"empresa": empresa, "gestion": gestion, "trimestre": trimestre, "activo": activo,
            "deudas_bancarias_cp": deuda, "deudas_bancarias_lp": 0.0, "disponibilidades": disponible}


def test_verificacion_de_esquemas_compara_la_transicion_2024_t1_con_otros_t1():
    filas = []
    for empresa, salto in (("DIN", 30.0), ("FAN", 0.0)):
        filas += [
            _fila(empresa, 2022, 4, 40.0, 10.0), _fila(empresa, 2023, 1, 41.0, 11.0),  # T4 -> T1 normal
            _fila(empresa, 2023, 4, 40.0, 10.0), _fila(empresa, 2024, 1, 40.0 - salto, 12.0),  # cambio de esquema
        ]
    filas.append(_fila("GUA", 2023, 3, 10.0, 10.0))  # sin T4 previo: no es transición
    filas.append(_fila("GUA", 2024, 1, 90.0, 10.0))
    resultado = pipeline_v2.verificacion_esquemas(pd.DataFrame(filas))
    deuda = resultado["deuda_bancaria"]
    assert deuda["transicion_2024_t1"]["n"] == 2
    assert deuda["transicion_2024_t1"]["mediana"] == pytest.approx(0.15)  # |Δ| 0.30 y 0.00
    assert deuda["transicion_2024_t1"]["proporcion_mayor_5pp"] == pytest.approx(0.5)
    assert deuda["otras_t4_t1"]["n"] == 2
    assert deuda["otras_t4_t1"]["mediana"] == pytest.approx(0.01)
    assert resultado["disponibilidades"]["transicion_2024_t1"]["mediana"] == pytest.approx(0.02)


def _pares(filas):
    return {
        "empresa": np.array([f[0] for f in filas], dtype=object),
        "h": np.array([f[1] for f in filas]),
        "variable": np.array([f[2] for f in filas]),
        "real": np.zeros(len(filas)),
        "pred": {m: np.array([f[3] for f in filas], float)
                 for m in ("red", "naive", "naive_estacional", "promedio_4")},
    }


def test_comparacion_de_universos_cuenta_pares_comunes_y_exclusivos():
    v1 = _pares([("DIN", 1, 0, 0.1), ("FAN", 1, 0, 0.1), ("DIN", 2, 0, 0.1)])
    v2 = _pares([("DIN", 1, 0, 0.2), ("DIN", 2, 0, 0.2), ("TDE", 1, 0, 0.2)])
    resumen = pipeline_v2.comparar_pares({"2025-T4": v1}, {"2025-T4": v2})
    assert resumen["2025-T4"] == {
        "n_v1": 3, "n_v2": 3, "n_comunes": 2,
        "empresas_solo_v1": ["FAN"], "empresas_solo_v2": ["TDE"],
    }


def test_bootstrap_v2_contra_v1_sobre_la_interseccion():
    v1 = {"2025-T4": _pares([("DIN", 1, 0, 0.3), ("FAN", 1, 0, 0.3)])}
    v2 = {"2025-T4": _pares([("DIN", 1, 0, 0.1), ("FAN", 1, 0, 0.2), ("TDE", 1, 0, 0.0)])}
    resultado = pipeline_v2.bootstrap_v2_contra_v1(v1, v2, replicas=100)
    # pares comunes: DIN y FAN; MAE v2 0.15, v1 0.3 -> diferencia -0.15
    assert resultado["diferencia"] == pytest.approx(-0.15)
    assert resultado["n_pares"] == 2


def test_reproduccion_v1_compara_metricas_y_modelo_elegido(tmp_path):
    guardado = {"origenes": {"2025-T4": {"elegido": "mlp_v6_o64", "metricas": {"red": {"1": {"activo": 0.1}}}}}}
    ruta = tmp_path / "metricas.json"
    ruta.write_text(json.dumps(guardado), encoding="utf-8")

    class Config:
        nombre = "mlp_v6_o64"

    propio = {"2025-T4": {"elegido": {"config": Config()}, "metricas": {"red": {"1": {"activo": 0.1}}}}}
    assert pipeline_v2.reproduccion_v1(propio, ruta)["reproduce"] is True
    propio["2025-T4"]["metricas"]["red"]["1"]["activo"] = 0.1000001
    resultado = pipeline_v2.reproduccion_v1(propio, ruta)
    assert resultado["reproduce"] is False
    assert resultado["detalle"]["2025-T4"]["metricas_iguales"] is False
