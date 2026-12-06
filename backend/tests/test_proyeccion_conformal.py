"""Pruebas de las bandas conformal (split conformal con residuos de varios
orígenes previos): cuantiles con corrección de muestra finita, residuos en
log de los niveles y ausencia de fuga de calibración."""
import math

import numpy as np
import pandas as pd
import pytest

from ml.proyeccion import conformal, datos

I = datos.indice_trimestre


def test_cuantiles_con_correccion_de_muestra_finita():
    residuos = np.arange(1, 20, dtype=float)  # n = 19 -> (n+1) = 20
    inferior, superior = conformal.cuantiles_conformal(residuos, cobertura=0.8)
    # cola inferior: k = floor(20 * 0.1) = 2 -> 2.º menor; superior: k = ceil(20 * 0.9) = 18 -> 18.º menor
    assert inferior == 2.0
    assert superior == 18.0


def test_cuantiles_desordenados_y_con_n_no_multiplo():
    residuos = np.array([0.5, -0.2, 0.1, 0.9, -0.7, 0.3, 0.0, -0.1, 0.4, 0.2, -0.3, 0.6])  # n = 12
    inferior, superior = conformal.cuantiles_conformal(residuos, cobertura=0.8)
    ordenados = np.sort(residuos)
    assert inferior == ordenados[math.floor(13 * 0.1) - 1]  # k = 1
    assert superior == ordenados[math.ceil(13 * 0.9) - 1]  # k = 12


def test_con_pocos_residuos_la_banda_es_infinita():
    inferior, superior = conformal.cuantiles_conformal(np.array([0.1, 0.2, 0.3]), cobertura=0.8)
    assert inferior == -math.inf and superior == math.inf


def test_origenes_de_calibracion_terminan_en_o_menos_4():
    disponibles = [I(a, 4) for a in range(2018, 2026)]
    assert conformal.origenes_calibracion(I(2022, 4), disponibles) == [I(a, 4) for a in range(2018, 2022)]
    assert conformal.origenes_calibracion(I(2025, 4), disponibles) == [I(a, 4) for a in range(2018, 2025)]
    assert conformal.origenes_calibracion(I(2018, 4), disponibles) == []


def _panel():
    filas = []
    for empresa, paso in (("DIN", 0.05), ("FAN", 0.01), ("AGU", 0.03)):
        for k, indice in enumerate(range(I(2023, 1), I(2026, 3) + 1)):
            gestion, trimestre = datos.trimestre_de_indice(indice)
            nivel = 100 * math.exp(paso * k)
            filas.append({"empresa": empresa, "sector": "Industrial", "gestion": gestion, "trimestre": trimestre,
                          "activo": nivel, "pasivo": 0.4 * nivel, "patrimonio": 0.6 * nivel})
    return datos.construir_panel(pd.DataFrame(filas))


def test_residuos_acumulados_en_log_de_niveles():
    panel = _panel()
    origen = I(2024, 4)
    din = panel.fila("DIN")
    prediccion = {din: np.full((4, 3), 0.02)}
    residuos = conformal.residuos_acumulados(panel, origen, prediccion, horizonte=4)
    # real: log(x_{O+h}/x_O) = 0.05 h; predicho: 0.02 h
    for h in range(1, 5):
        np.testing.assert_allclose(residuos[(h, "activo")], [0.03 * h])
    # AGU se evalúa antes de 2026; aquí no tiene predicción y no aporta
    assert len(residuos[(1, "pasivo")]) == 1


def test_residuos_no_incluyen_trimestres_no_evaluables_ni_sin_dato():
    panel = _panel()
    agu = panel.fila("AGU")
    residuos = conformal.residuos_acumulados(panel, I(2025, 4), {agu: np.zeros((4, 3))}, horizonte=4)
    assert all(len(r) == 0 for r in residuos.values())  # AGU no se evalúa en 2026


def test_bandas_de_un_origen_usan_solo_origenes_previos():
    rng = np.random.default_rng(0)
    por_origen = {
        I(a, 4): {(h, v): rng.normal(0, 0.05 * h, 30) for h in range(1, 5) for v in datos.VARIABLES}
        for a in range(2018, 2026)
    }
    bandas = conformal.bandas_para_origen(I(2023, 4), por_origen, horizonte=4)
    # cambiar los residuos de los orígenes posteriores a O-4 (2023-T4 y siguientes) no cambia nada
    alterado = {o: dict(c) for o, c in por_origen.items()}
    for o in alterado:
        if o > I(2023, 4) - 4:
            alterado[o] = {celda: r + 100.0 for celda, r in alterado[o].items()}
    assert conformal.bandas_para_origen(I(2023, 4), alterado, horizonte=4) == bandas
    # y sí usa todos los previos (2018..2022 T4: 5 orígenes x 30 residuos)
    assert bandas["1"]["activo"]["n"] == 150
    assert bandas["1"]["activo"]["origenes"] == [datos.etiqueta(I(a, 4)) for a in range(2018, 2023)]
    juntos = np.concatenate([por_origen[I(a, 4)][(2, "pasivo")] for a in range(2018, 2023)])
    assert bandas["2"]["pasivo"]["acumulado"] == list(conformal.cuantiles_conformal(juntos, 0.8))


def test_cobertura_cuenta_reales_dentro_de_la_banda():
    bandas = {"1": {"activo": {"acumulado": [-0.1, 0.1]}}}
    real = np.array([100.0, 120.0, 95.0])
    predicho = np.array([100.0, 100.0, 100.0])
    # e^0.1 = 1.105: 100 y 95 adentro, 120 afuera
    assert conformal.cobertura(real, predicho, bandas["1"]["activo"]["acumulado"]) == pytest.approx(2 / 3)


def test_aciertos_por_celda_comparan_el_nivel_real_con_la_banda():
    panel = _panel()
    origen = I(2024, 4)
    din = panel.fila("DIN")
    prediccion = {din: np.full((4, 3), 0.02)}
    # residuo real de DIN: 0.03 h. Banda h=1 [-0.01, 0.04] lo contiene; h=2 [-0.01, 0.05] no (0.06)
    bandas = {str(h): {v: {"acumulado": [-0.01, 0.04 if h == 1 else 0.05]} for v in datos.VARIABLES}
              for h in range(1, 5)}
    aciertos = conformal.aciertos_por_celda(panel, origen, prediccion, bandas, horizonte=4)
    assert aciertos[(1, "activo")].tolist() == [True]
    assert aciertos[(2, "activo")].tolist() == [False]
    # mismos pares que los residuos: AGU sin predicción no aparece
    assert all(len(a) == 1 for a in aciertos.values())


def test_resumen_de_cobertura_por_celda_horizonte_variable_y_global():
    por_origen = {
        I(2022, 4): {(1, "activo"): np.array([True, False]), (1, "pasivo"): np.array([True])},
        I(2023, 4): {(1, "activo"): np.array([True, True]), (1, "pasivo"): np.array([False])},
    }
    resumen = conformal.resumir_cobertura(por_origen)
    assert resumen["por_origen"]["2022-T4"]["1"]["activo"] == {"cobertura": 0.5, "n": 2}
    assert resumen["por_horizonte_variable"]["1"]["activo"] == {"cobertura": 0.75, "n": 4}
    assert resumen["por_horizonte_variable"]["1"]["pasivo"] == {"cobertura": 0.5, "n": 2}
    assert resumen["por_variable"]["activo"] == {"cobertura": 0.75, "n": 4}
    assert resumen["por_origen_global"]["2023-T4"] == {"cobertura": 2 / 3, "n": 3}
    assert resumen["global"] == {"cobertura": 4 / 6, "n": 6}
