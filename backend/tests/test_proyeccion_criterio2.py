"""Pruebas del criterio 2 (docs/ml/criterio_aceptacion_v2.md): métrica de
MAE de la variación promediada en variables y horizontes, mejor referencia,
bootstrap pareado por empresa y veredicto. Casos chicos calculados a mano."""
import math

import numpy as np
import pandas as pd
import pytest

from ml.proyeccion import datos, metricas
from ml.proyeccion.evaluacion import calcular_metricas_origen, pares_variacion

I = datos.indice_trimestre


def _pares(filas):
    """filas: (empresa, h, variable, real, {modelo: predicción})."""
    modelos = sorted(filas[0][4])
    return {
        "empresa": np.array([f[0] for f in filas]),
        "h": np.array([f[1] for f in filas]),
        "variable": np.array([f[2] for f in filas]),
        "real": np.array([f[3] for f in filas], float),
        "pred": {m: np.array([f[4][m] for f in filas], float) for m in modelos},
    }


# ---------------------------------------------------------------------------
# Métrica del criterio 2
# ---------------------------------------------------------------------------

def test_mae_criterio2_promedia_celdas_de_horizonte_y_variable():
    pares = _pares([
        ("DIN", 1, 0, 0.0, {"red": 0.1}),
        ("FAN", 1, 0, 0.0, {"red": -0.3}),  # celda (1, activo): MAE 0.2
        ("DIN", 2, 0, 0.0, {"red": 0.4}),  # celda (2, activo): MAE 0.4
        ("DIN", 1, 1, 0.0, {"red": 0.6}),  # celda (1, pasivo): MAE 0.6
        ("DIN", 4, 1, 0.0, {"red": 9.0}),  # h = 4 fuera de los horizontes pedidos
    ])
    assert metricas.mae_criterio2(pares, "red", horizontes=(1, 2, 3)) == pytest.approx((0.2 + 0.4 + 0.6) / 3)
    assert metricas.mae_criterio2(pares, "red", horizontes=(1, 2, 3, 4)) == pytest.approx((0.2 + 0.4 + 0.6 + 9.0) / 4)


def test_mejor_referencia_es_la_de_menor_mae_sobre_los_mismos_pares():
    pares = _pares([
        ("DIN", 1, 0, 0.1, {"red": 0.1, "naive": 0.0, "naive_estacional": 0.3, "promedio_4": 0.15}),
        ("FAN", 1, 0, 0.2, {"red": 0.2, "naive": 0.0, "naive_estacional": 0.1, "promedio_4": 0.15}),
    ])
    # naive 0.15, estacional 0.15, promedio 0.05
    assert metricas.mejor_referencia(pares, horizontes=(1,)) == "promedio_4"


def test_pares_variacion_coinciden_con_las_metricas_por_celda():
    def serie(empresa, paso, sector="Industrial"):
        filas = []
        for k, indice in enumerate(range(I(2024, 1), I(2026, 3) + 1)):
            gestion, trimestre = datos.trimestre_de_indice(indice)
            nivel = 100 * math.exp(paso * k + 0.03 * (k % 3))
            filas.append({"empresa": empresa, "sector": sector, "gestion": gestion, "trimestre": trimestre,
                          "activo": nivel, "pasivo": 0.4 * nivel, "patrimonio": 0.6 * nivel})
        return filas

    panel = datos.construir_panel(pd.DataFrame(serie("DIN", 0.1) + serie("FAN", 0.02) + serie("AGU", 0.05)))
    origen = I(2025, 4)
    rng = np.random.default_rng(0)
    filas = [panel.fila("DIN"), panel.fila("FAN"), panel.fila("AGU")]
    predicciones = {m: {e: rng.normal(0, 0.05, (4, 3)) for e in filas} for m in ("red", "naive")}
    predicciones["naive"][panel.fila("FAN")][1, 2] = np.nan  # este par sale para todos
    pares = pares_variacion(panel, origen, predicciones, horizonte=4)
    assert "AGU" not in set(pares["empresa"])  # no se evalúa en 2026
    celdas = calcular_metricas_origen(panel, origen, predicciones, horizonte=4)
    for h in (1, 2, 3):
        for v, variable in enumerate(datos.VARIABLES):
            en_celda = (pares["h"] == h) & (pares["variable"] == v)
            for modelo in ("red", "naive"):
                mae = np.mean(np.abs(pares["real"][en_celda] - pares["pred"][modelo][en_celda]))
                assert mae == pytest.approx(celdas[modelo][str(h)][variable]["mae_variacion"])
            assert en_celda.sum() == celdas["red"][str(h)][variable]["n_variacion"]
    assert not np.any(pares["h"] == 4)  # 2026-T4 no existe


# ---------------------------------------------------------------------------
# Bootstrap pareado por empresa
# ---------------------------------------------------------------------------

def test_errores_por_empresa_juntan_todos_los_origenes():
    sumas = metricas.sumas_por_empresa(
        empresas=np.array(["DIN", "FAN", "DIN", "DIN"]),
        error_red=np.array([0.1, 0.2, 0.3, 0.4]),
        error_ref=np.array([0.2, 0.2, 0.2, 0.2]),
    )
    assert sumas["empresas"] == ["DIN", "FAN"]
    np.testing.assert_allclose(sumas["red"], [0.8, 0.2])
    np.testing.assert_allclose(sumas["ref"], [0.6, 0.2])
    np.testing.assert_array_equal(sumas["n"], [3, 1])


def test_diferencia_de_una_replica_a_mano():
    # A: errores red (0.5, 0.5), ref (1, 1); B: red (1.5, 1.5), ref (0.5, 0.5)
    sumas = {"empresas": ["A", "B"], "red": np.array([1.0, 3.0]), "ref": np.array([2.0, 1.0]), "n": np.array([2, 2])}
    assert metricas.diferencia_replica(sumas, np.array([0, 1])) == pytest.approx((4 - 3) / 4)
    assert metricas.diferencia_replica(sumas, np.array([0, 0])) == pytest.approx((2 - 4) / 4)
    assert metricas.diferencia_replica(sumas, np.array([1, 1])) == pytest.approx((6 - 2) / 4)


def test_bootstrap_da_la_diferencia_media_y_un_ic_por_percentiles():
    empresas = np.array(["A", "A", "B", "B"])
    red = np.array([0.5, 0.5, 1.5, 1.5])
    ref = np.array([1.0, 1.0, 0.5, 0.5])
    resultado = metricas.bootstrap_pareado_por_empresa(empresas, red, ref, replicas=2000, semilla=1)
    assert resultado["diferencia"] == pytest.approx(0.25)
    # con dos empresas solo hay 3 valores posibles: -0.5, 0.25 y 1.0
    assert resultado["ic_inferior"] == pytest.approx(-0.5)
    assert resultado["ic_superior"] == pytest.approx(1.0)
    assert resultado["n_empresas"] == 2 and resultado["n_pares"] == 4
    # media de las réplicas: cerca del valor esperado 0.25·(-0.5) + 0.5·0.25 + 0.25·1.0 = 0.25
    assert resultado["media_replicas"] == pytest.approx(0.25, abs=0.03)
    assert resultado["replicas"] == 2000 and resultado["semilla"] == 1
    otra = metricas.bootstrap_pareado_por_empresa(empresas, red, ref, replicas=2000, semilla=1)
    assert otra == resultado  # semilla fija: reproducible


def test_bootstrap_con_diferencia_igual_en_todas_las_empresas_es_degenerado():
    empresas = np.array(["A", "B", "C"])
    resultado = metricas.bootstrap_pareado_por_empresa(
        empresas, np.array([0.1, 0.2, 0.3]), np.array([0.2, 0.3, 0.4]), replicas=500, semilla=3,
    )
    assert resultado["diferencia"] == pytest.approx(-0.1)
    assert resultado["ic_inferior"] == pytest.approx(-0.1)
    assert resultado["ic_superior"] == pytest.approx(-0.1)


def test_percentiles_del_ic_sobre_replicas_conocidas():
    diferencias = np.arange(1, 101, dtype=float)  # 1..100
    inferior, superior = metricas.intervalo_percentiles(diferencias, nivel=0.95)
    assert inferior == pytest.approx(np.percentile(diferencias, 2.5))
    assert superior == pytest.approx(np.percentile(diferencias, 97.5))


# ---------------------------------------------------------------------------
# Veredicto del criterio 2
# ---------------------------------------------------------------------------

def _mae(red, naive, estacional=1.0, promedio=1.0):
    return {"red": red, "naive": naive, "naive_estacional": estacional, "promedio_4": promedio}


def test_veredicto_criterio2_exige_principal_mayoria_y_significancia():
    mae = {
        "2025-T4": _mae(0.05, 0.06),
        "2022-T4": _mae(0.05, 0.04),
        "2023-T4": _mae(0.03, 0.04),
        "2024-T4": _mae(0.03, 0.05, estacional=0.04),
    }
    robustez = ["2022-T4", "2023-T4", "2024-T4"]
    significativo = {"diferencia": -0.01, "ic_inferior": -0.02, "ic_superior": -0.001}
    resultado = metricas.veredicto_criterio2(mae, "2025-T4", robustez, significativo)
    assert resultado["cumple"] is True
    assert resultado["robustez_ganados"] == 2
    assert resultado["detalle"]["2024-T4"]["mejor_referencia"] == "naive_estacional"

    no_significativo = {"diferencia": -0.01, "ic_inferior": -0.02, "ic_superior": 0.0}
    resultado = metricas.veredicto_criterio2(mae, "2025-T4", robustez, no_significativo)
    assert resultado["cumple"] is False and resultado["significativo"] is False

    mae["2025-T4"]["red"] = 0.07
    assert metricas.veredicto_criterio2(mae, "2025-T4", robustez, significativo)["cumple"] is False


def test_horizontes_del_criterio2_por_origen():
    assert metricas.horizontes_criterio2("2025-T4") == (1, 2, 3)
    assert metricas.horizontes_criterio2("2022-T4") == (1, 2, 3, 4)


# ---------------------------------------------------------------------------
# Evaluación del criterio 2 sobre varios orígenes y sobre la intersección
# ---------------------------------------------------------------------------

def _pares_origen(filas):
    return _pares([(e, h, v, r, {"red": p, "naive": n, "naive_estacional": 1.0, "promedio_4": 1.0})
                   for e, h, v, r, p, n in filas])


def test_filtrar_pares_por_claves_comunes():
    from ml.proyeccion import criterio2

    a = _pares_origen([("DIN", 1, 0, 0.0, 0.1, 0.2), ("FAN", 1, 0, 0.0, 0.1, 0.2), ("DIN", 2, 1, 0.0, 0.1, 0.2)])
    b = _pares_origen([("DIN", 1, 0, 0.0, 0.3, 0.2), ("DIN", 2, 1, 0.0, 0.3, 0.2)])
    comunes = criterio2.claves(a) & criterio2.claves(b)
    filtrado = criterio2.filtrar_pares(a, comunes)
    assert list(filtrado["empresa"]) == ["DIN", "DIN"]
    np.testing.assert_allclose(filtrado["pred"]["red"], [0.1, 0.1])


def test_evaluar_criterio2_usa_la_mejor_referencia_de_cada_origen_en_el_bootstrap():
    from ml.proyeccion import criterio2

    pares = {
        # en 2025-T4 la mejor referencia es naive (error 0.2 contra 1.0)
        "2025-T4": _pares_origen([("DIN", 1, 0, 0.0, 0.1, 0.2), ("FAN", 1, 0, 0.0, 0.1, 0.2)]),
        "2022-T4": _pares_origen([("DIN", 1, 0, 0.0, 0.1, 0.2)]),
        "2023-T4": _pares_origen([("DIN", 4, 0, 0.0, 0.1, 0.2)]),
        "2024-T4": _pares_origen([("FAN", 1, 0, 0.0, 0.3, 0.2)]),
    }
    resultado = criterio2.evaluar(pares, "2025-T4", ["2022-T4", "2023-T4", "2024-T4"], replicas=200)
    assert resultado["mae"]["2025-T4"]["red"] == pytest.approx(0.1)
    assert resultado["veredicto"]["detalle"]["2025-T4"]["mejor_referencia"] == "naive"
    assert resultado["veredicto"]["robustez_ganados"] == 2
    # agregado: red (0.1·4 + 0.3) / 5 = 0.14; referencia 0.2 -> diferencia -0.06
    assert resultado["bootstrap"]["diferencia"] == pytest.approx(-0.06)
    assert resultado["bootstrap"]["n_pares"] == 5
