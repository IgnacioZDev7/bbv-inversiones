"""Pruebas de la receta de producción de la red de proyección
(backend/ml/proyeccion/produccion.py): orígenes de calibración, selección de
empresas a proyectar, armado de proyecciones y del panel de validación,
serialización JSON, decisión campeona/retadora y pesos guardados en bytes."""
import json
import math

import numpy as np
import pandas as pd
import pytest

from ml.proyeccion import datos, produccion

I = datos.indice_trimestre


def _serie(empresa, desde, hasta, sector="Industrial", huecos=(), base=100.0, paso=0.05, ruido=None):
    filas = []
    for k, indice in enumerate(range(desde, hasta + 1)):
        if indice in huecos:
            continue
        gestion, trimestre = datos.trimestre_de_indice(indice)
        nivel = base * math.exp(paso * k + (0.0 if ruido is None else ruido[k]))
        filas.append({
            "empresa": empresa, "sector": sector, "gestion": gestion, "trimestre": trimestre,
            "activo": nivel, "pasivo": nivel * 0.4, "patrimonio": nivel * 0.6,
        })
    return filas


def _bandas(inferior, superior, horizonte=4):
    return {
        str(h): {v: {"acumulado": [inferior, superior], "n": 100} for v in datos.VARIABLES}
        for h in range(1, horizonte + 1)
    }


# ---------------------------------------------------------------------------
# Orígenes de calibración de las bandas de producción
# ---------------------------------------------------------------------------

def test_calibracion_de_2026_t3_usa_cierres_anuales_y_2025_t3():
    origenes = produccion.origenes_calibracion_produccion(I(2026, 3))
    assert origenes == [I(a, 4) for a in range(2018, 2025)] + [I(2025, 3)]


def test_calibracion_no_duplica_o_menos_4_si_ya_es_cierre_de_anio():
    origenes = produccion.origenes_calibracion_produccion(I(2026, 4))
    assert origenes == [I(a, 4) for a in range(2018, 2026)]


def test_calibracion_nunca_usa_origenes_posteriores_a_o_menos_4():
    for origen in (I(2026, 1), I(2026, 2), I(2026, 3), I(2027, 2)):
        assert max(produccion.origenes_calibracion_produccion(origen)) == origen - 4


# ---------------------------------------------------------------------------
# Qué empresas se proyectan
# ---------------------------------------------------------------------------

def _panel_produccion():
    filas = (
        _serie("DIN", I(2023, 1), I(2026, 3))
        + _serie("NXS", I(2023, 1), I(2026, 2), paso=0.02)
        + _serie("AGU", I(2018, 1), I(2022, 1))
        + _serie("GAP", I(2023, 1), I(2026, 3), huecos={I(2025, 4)})
        + _serie("BIT", I(2023, 1), I(2026, 3))
    )
    return datos.construir_panel(pd.DataFrame(filas))


def test_planificacion_proyecta_solo_empresas_que_siguen_publicando():
    panel = _panel_produccion()
    origen = I(2026, 3)
    plan = produccion.planificar_proyecciones(panel, origen)

    assert plan["DIN"] == {"origen": I(2026, 3), "motivo": None}
    assert plan["NXS"] == {"origen": I(2026, 2), "motivo": None}
    assert plan["AGU"]["origen"] is None
    assert plan["AGU"]["motivo"].startswith("Dejó de publicar")
    assert "2022-T1" in plan["AGU"]["motivo"]
    assert plan["GAP"]["origen"] is None
    assert plan["GAP"]["motivo"].startswith("Ventana incompleta")
    assert plan["BIT"]["origen"] is None
    assert plan["BIT"]["motivo"].startswith("Excluida")


def test_empresas_no_evaluables_en_2026_no_se_proyectan():
    panel = datos.construir_panel(pd.DataFrame(_serie("MSC", I(2023, 1), I(2026, 3))))
    plan = produccion.planificar_proyecciones(panel, I(2026, 3))
    assert plan["MSC"]["origen"] is None
    assert plan["MSC"]["motivo"].startswith("Dejó de publicar")


def test_armado_de_proyecciones_en_bs_con_bandas_e_historia():
    panel = _panel_produccion()
    origen = I(2026, 3)
    plan = produccion.planificar_proyecciones(panel, origen)
    predicciones = {"DIN": np.full((4, 3), 0.01), "NXS": np.full((4, 3), -0.02)}
    salida = produccion.armar_proyecciones(panel, plan, predicciones, _bandas(-0.1, 0.2), origen)

    assert salida["origen"] == "2026-T3"
    assert salida["horizonte"] == 4
    din = salida["empresas"]["DIN"]
    ultimo = panel.niveles[panel.fila("DIN"), panel.posicion(origen), 0]
    assert din["sector"] == "Industrial"
    assert din["ultimo_trimestre"] == "2026-T3"
    assert din["motivo"] is None
    assert len(din["historia"]) == produccion.HISTORIA_TRIMESTRES
    assert din["historia"][-1]["trimestre"] == "2026-T3"
    assert din["historia"][-1]["activo"] == pytest.approx(1000 * ultimo)

    assert [p["trimestre"] for p in din["proyeccion"]] == ["2026-T4", "2027-T1", "2027-T2", "2027-T3"]
    h2 = din["proyeccion"][1]
    assert h2["h"] == 2
    nivel = 1000 * ultimo * math.exp(0.02)
    assert h2["activo"]["nivel_bs"] == pytest.approx(nivel)
    assert h2["activo"]["variacion_log"] == pytest.approx(0.01)
    assert h2["activo"]["variacion_pct"] == pytest.approx(100 * (math.exp(0.01) - 1))
    assert h2["activo"]["variacion_acumulada_pct"] == pytest.approx(100 * (math.exp(0.02) - 1))
    assert h2["activo"]["banda_inferior_bs"] == pytest.approx(nivel * math.exp(-0.1))
    assert h2["activo"]["banda_superior_bs"] == pytest.approx(nivel * math.exp(0.2))

    nxs = salida["empresas"]["NXS"]
    assert nxs["ultimo_trimestre"] == "2026-T2"
    assert nxs["proyeccion"][0]["trimestre"] == "2026-T3"

    agu = salida["empresas"]["AGU"]
    assert agu["proyeccion"] is None
    assert agu["motivo"].startswith("Dejó de publicar")
    assert agu["historia"][-1]["trimestre"] == "2022-T1"


def test_historia_marca_huecos_con_none():
    panel = _panel_produccion()
    origen = I(2026, 3)
    plan = produccion.planificar_proyecciones(panel, origen)
    salida = produccion.armar_proyecciones(panel, plan, {}, _bandas(-0.1, 0.1), origen)
    gap = {fila["trimestre"]: fila for fila in salida["empresas"]["GAP"]["historia"]}
    assert gap["2025-T4"]["activo"] is None
    assert gap["2026-T1"]["activo"] is not None


# ---------------------------------------------------------------------------
# Serialización JSON
# ---------------------------------------------------------------------------

def test_a_json_convierte_numpy_nan_e_infinito():
    objeto = {
        "nan": np.float64("nan"), "inf": np.inf, "menos_inf": -math.inf,
        "entero": np.int64(3), "lista": (np.float32(1.5), 2), 4: np.array([1.0, np.nan]),
    }
    limpio = produccion.a_json(objeto)
    texto = json.dumps(limpio, allow_nan=False)
    assert json.loads(texto) == {
        "nan": None, "inf": None, "menos_inf": None, "entero": 3, "lista": [1.5, 2], "4": [1.0, None],
    }


def test_bandas_infinitas_quedan_como_none_en_la_proyeccion():
    panel = _panel_produccion()
    origen = I(2026, 3)
    plan = produccion.planificar_proyecciones(panel, origen)
    salida = produccion.armar_proyecciones(
        panel, plan, {"DIN": np.zeros((4, 3))}, _bandas(-math.inf, math.inf), origen,
    )
    limpio = produccion.a_json(salida)
    json.dumps(limpio, allow_nan=False)
    celda = limpio["empresas"]["DIN"]["proyeccion"][0]["activo"]
    assert celda["banda_inferior_bs"] == 0.0
    assert celda["banda_superior_bs"] is None


# ---------------------------------------------------------------------------
# Panel de validación (predicho vs. real)
# ---------------------------------------------------------------------------

def _panel_validacion():
    filas = _serie("DIN", I(2023, 1), I(2026, 3), paso=0.05) + _serie("FAN", I(2023, 1), I(2026, 3), paso=0.0)
    return datos.construir_panel(pd.DataFrame(filas))


def test_validacion_desde_backtest_calcula_errores_metricas_y_cobertura():
    panel = _panel_validacion()
    origen = I(2025, 4)
    prediccion = {panel.fila("DIN"): np.full((4, 3), 0.02), panel.fila("FAN"): np.full((4, 3), 0.02)}
    filas = produccion.filas_validacion_desde_backtest(panel, origen, prediccion)
    validacion = produccion.armar_validacion(filas, "2025-T4", _bandas(-0.1, 0.1), fuente="prueba")

    assert validacion["origen"] == "2025-T4"
    assert validacion["trimestres"] == ["2026-T1", "2026-T2", "2026-T3", "2026-T4"]
    metricas = validacion["metricas"]
    # DIN: real 0.05, predicho 0.02 -> 0.03; FAN: real 0, predicho 0.02 -> 0.02
    assert metricas["mae_variacion"]["red"]["1"]["activo"] == pytest.approx(0.025)
    assert metricas["mae_variacion"]["naive"]["1"]["activo"] == pytest.approx(0.025)
    assert metricas["mae_variacion"]["red"]["4"]["activo"] is None  # 2026-T4 no publicado
    assert metricas["n_pares"]["1"]["activo"] == 2
    assert metricas["n_pares"]["4"]["activo"] == 0
    assert metricas["mae_variacion_promedio"]["red"] == pytest.approx(0.025)
    # residuos acumulados DIN 0.03h y FAN -0.02h, h=1..3: todos dentro de [-0.1, 0.1]
    assert metricas["cobertura_banda"]["global"] == {"cobertura": 1.0, "n": 18}

    din = validacion["empresas"]["DIN"]
    assert din["sector"] == "Industrial"
    fila_h1 = din["series"]["activo"][0]
    base = 1000 * panel.niveles[panel.fila("DIN"), panel.posicion(origen), 0]
    assert fila_h1["trimestre"] == "2026-T1"
    assert fila_h1["predicho_bs"] == pytest.approx(base * math.exp(0.02))
    assert fila_h1["real_bs"] == pytest.approx(base * math.exp(0.05))
    assert fila_h1["error_abs_bs"] == pytest.approx(abs(base * math.exp(0.02) - base * math.exp(0.05)))
    assert fila_h1["error_pct"] == pytest.approx(100 * abs(math.exp(0.02) - math.exp(0.05)) / math.exp(0.05))
    assert fila_h1["naive_bs"] == pytest.approx(base)
    assert fila_h1["dentro_banda"] is True
    fila_h4 = din["series"]["activo"][3]
    assert fila_h4["real_bs"] is None and fila_h4["dentro_banda"] is None and fila_h4["error_pct"] is None


def test_cobertura_cuenta_solo_reales_publicados():
    panel = _panel_validacion()
    origen = I(2025, 4)
    prediccion = {panel.fila("DIN"): np.full((4, 3), 0.02)}
    filas = produccion.filas_validacion_desde_backtest(panel, origen, prediccion)
    # residuos DIN: 0.03, 0.06, 0.09 -> solo h=1 cae en [-0.01, 0.05]
    validacion = produccion.armar_validacion(filas, "2025-T4", _bandas(-0.01, 0.05), fuente="prueba")
    cobertura = validacion["metricas"]["cobertura_banda"]
    assert cobertura["global"]["n"] == 9
    assert cobertura["global"]["cobertura"] == pytest.approx(1 / 3)
    assert cobertura["por_horizonte"]["1"]["cobertura"] == 1.0
    assert cobertura["por_horizonte"]["4"]["n"] == 0


def test_validacion_desde_csv_de_backtesting(tmp_path):
    columnas = ("origen,empresa,sector,modelo,h,trimestre,variable,variacion_predicha,variacion_real,"
                "nivel_origen_bs,nivel_predicho_bs,nivel_real_bs,banda_inferior_bs,banda_superior_bs")
    lineas = [columnas]
    for modelo, variacion in (("red", 0.02), ("naive", 0.0), ("naive_estacional", 0.01), ("gru", 0.5)):
        for variable in datos.VARIABLES:
            acumulado = 0.0
            for h in range(1, 5):
                acumulado += variacion
                real = "" if h == 4 else f"{0.05}"
                nivel_real = "" if h == 4 else f"{1000 * math.exp(0.05 * h)}"
                lineas.append(
                    f"2025-T4,DIN,Industrial,{modelo},{h},{datos.etiqueta(I(2025, 4) + h)},{variable},"
                    f"{variacion},{real},1000.0,{1000 * math.exp(acumulado)},{nivel_real},,"
                )
    lineas.append("2024-T4,DIN,Industrial,red,1,2025-T1,activo,0.9,0.05,1000.0,1.0,1.0,,")
    ruta = tmp_path / "predicciones.csv"
    ruta.write_text("\n".join(lineas) + "\n", encoding="utf-8")

    filas = produccion.filas_validacion_desde_csv(ruta, "2025-T4")
    validacion = produccion.armar_validacion(filas, "2025-T4", _bandas(-0.1, 0.1), fuente="csv")

    assert set(validacion["empresas"]) == {"DIN"}
    metricas = validacion["metricas"]
    assert metricas["mae_variacion"]["red"]["1"]["activo"] == pytest.approx(0.03)
    assert metricas["mae_variacion"]["naive_estacional"]["2"]["pasivo"] == pytest.approx(0.04)
    assert metricas["n_pares"]["1"]["activo"] == 1
    fila = validacion["empresas"]["DIN"]["series"]["patrimonio"][1]
    assert fila["predicho_bs"] == pytest.approx(1000 * math.exp(0.04))
    assert fila["naive_estacional_bs"] == pytest.approx(1000 * math.exp(0.02))
    assert validacion["empresas"]["DIN"]["series"]["activo"][3]["real_bs"] is None


# ---------------------------------------------------------------------------
# Campeona / retadora
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("retadora, campeona, activa", [
    (0.040, 0.050, True),
    (0.050, 0.050, True),  # empate: se activa (<=)
    (0.051, 0.050, False),
    (0.040, None, True),  # sin campeona
    (float("nan"), 0.050, False),  # sin pares no hay evidencia
])
def test_decision_campeona_retadora(retadora, campeona, activa):
    decision, motivo = produccion.decidir(retadora, campeona)
    assert decision is activa
    assert isinstance(motivo, str) and motivo


def test_puntajes_de_la_ventana_usan_los_mismos_pares_para_todos():
    filas = _serie("DIN", I(2023, 1), I(2026, 3), paso=0.05) + _serie("FAN", I(2023, 1), I(2026, 3), paso=0.0)
    panel = datos.construir_panel(pd.DataFrame(filas))
    origen = I(2025, 3)
    din, fan = panel.fila("DIN"), panel.fila("FAN")
    puntajes = produccion.puntajes_ventana(panel, origen, {
        "retadora": {din: np.full((4, 3), 0.05), fan: np.zeros((4, 3))},
        "campeona": {din: np.zeros((4, 3))},  # FAN fuera: no entra para ningún modelo
    })
    assert puntajes["ventana"] == ["2025-T4", "2026-T1", "2026-T2", "2026-T3"]
    assert puntajes["origen"] == "2025-T3"
    assert puntajes["n_empresas"] == 1
    assert puntajes["n_pares"] == 12
    assert puntajes["puntajes"]["retadora"] == pytest.approx(0.0)
    assert puntajes["puntajes"]["campeona"] == pytest.approx(0.05)
    assert puntajes["puntajes"]["naive"] == pytest.approx(0.05)


# ---------------------------------------------------------------------------
# Pesos en bytes (para guardarlos en la BD) e inferencia con ellos
# ---------------------------------------------------------------------------

def test_pesos_en_bytes_reproducen_la_prediccion_y_descartan_sectores_nuevos():
    from ml.proyeccion import modelos, ventanas
    from ml.proyeccion.escalado import EscaladorRobusto

    filas = (_serie("DIN", I(2015, 1), I(2020, 4), paso=0.05)
             + _serie("FAN", I(2015, 1), I(2020, 4), paso=0.02, sector="Comercio"))
    panel = datos.construir_panel(pd.DataFrame(filas))
    config = modelos.Configuracion("mlp", 6, 8)
    origen = I(2019, 4)
    entrenamiento = ventanas.ventanas_entrenamiento(panel, origen, 6, 4)
    escalador = EscaladorRobusto().ajustar(entrenamiento)
    redes = [modelos.entrenar(config, entrenamiento, escalador, 2, 4, semilla=s, epocas=2)[0] for s in (1, 2)]
    pesos = produccion.serializar_pesos(redes, config, panel.sectores)
    assert isinstance(pesos, bytes) and pesos

    directa = modelos.predecir(redes, ventanas.ventanas_pronostico(panel, origen, 6, 4), escalador, 2)
    filas_panel = [panel.fila("DIN"), panel.fila("FAN")]
    desde_bytes = produccion.predecir_con_pesos(pesos, escalador.a_dict(), panel, origen, filas_panel)
    np.testing.assert_allclose(desde_bytes[panel.fila("DIN")], directa[0], rtol=1e-6)
    np.testing.assert_allclose(desde_bytes[panel.fila("FAN")], directa[1], rtol=1e-6)

    con_sector_nuevo = datos.construir_panel(pd.DataFrame(
        filas + _serie("ZZZ", I(2015, 1), I(2020, 4), sector="Minero")
    ))
    filas_nuevas = [con_sector_nuevo.fila(e) for e in ("DIN", "FAN", "ZZZ")]
    prediccion = produccion.predecir_con_pesos(pesos, escalador.a_dict(), con_sector_nuevo, origen, filas_nuevas)
    assert set(prediccion) == {con_sector_nuevo.fila("DIN"), con_sector_nuevo.fila("FAN")}
    np.testing.assert_allclose(prediccion[con_sector_nuevo.fila("DIN")], directa[0], rtol=1e-6)


# ---------------------------------------------------------------------------
# Receta completa sobre un panel sintético chico (épocas recortadas)
# ---------------------------------------------------------------------------

@pytest.fixture
def epocas_cortas(monkeypatch):
    from ml.proyeccion import modelos

    monkeypatch.setattr(modelos, "EPOCAS_MAXIMAS", 4)
    monkeypatch.setattr(modelos, "PACIENCIA", 2)


def _df_sintetico():
    generador = np.random.default_rng(7)
    filas = []
    for empresa, sector, paso in (("DIN", "Industrial", 0.03), ("FAN", "Comercio", 0.01),
                                  ("IEL", "Eléctricas", 0.02), ("TDE", "Eléctricas", 0.015)):
        ruido = np.cumsum(generador.normal(0, 0.02, 60))
        filas += _serie(empresa, I(2012, 1), I(2026, 3), sector=sector, paso=paso, ruido=ruido)
    filas += _serie("AGU", I(2012, 1), I(2022, 1), sector="Industrial")
    filas += _serie("BIT", I(2015, 1), I(2026, 3), sector="Servicios")
    return pd.DataFrame(filas)


def test_receta_de_produccion_completa_y_determinista(epocas_cortas):
    df = _df_sintetico()
    calibracion = [I(2023, 4), I(2024, 4), I(2025, 3)]
    primera = produccion.entrenar_produccion(df, "hash-prueba", origenes_calibracion=calibracion, log=lambda *_: None)
    segunda = produccion.entrenar_produccion(df, "hash-prueba", origenes_calibracion=calibracion, log=lambda *_: None)

    assert primera["origen"] == I(2026, 3)
    version = primera["version"]
    assert version["receta"] == produccion.RECETA
    assert version["datos_hasta"] == "2026-T3"
    assert version["snapshot_sha256"] == "hash-prueba"
    assert isinstance(version["pesos"], bytes) and version["pesos"]
    assert version["config"]["modelo"]["ventana"] == 6
    assert version["config"]["sectores"] == sorted({"Industrial", "Comercio", "Eléctricas"})
    assert set(version["bandas"]) == {"1", "2", "3", "4"}
    assert version["bandas"]["1"]["activo"]["origenes"] == ["2023-T4", "2024-T4", "2025-T3"]
    empresas = version["proyecciones"]["empresas"]
    assert {e for e, d in empresas.items() if d["proyeccion"]} == {"DIN", "FAN", "IEL", "TDE"}
    assert empresas["AGU"]["proyeccion"] is None and empresas["BIT"]["proyeccion"] is None
    reciente = version["metricas"]["evaluacion_ventana_reciente"]
    assert reciente["origen"] == "2025-T3"
    assert set(reciente["puntajes"]) == {"retadora", "naive"}
    assert version["validacion"]["origen"] == "2025-T3"
    json_campos = {k: v for k, v in version.items() if k not in ("pesos", "fecha_entrenamiento")}
    json.dumps(json_campos, allow_nan=False)

    assert primera["version"]["proyecciones"] == segunda["version"]["proyecciones"]
    assert primera["version"]["bandas"] == segunda["version"]["bandas"]


def test_evaluacion_campeon_retador_con_la_version_activa(epocas_cortas):
    df = _df_sintetico()
    calibracion = [I(2024, 4), I(2025, 3)]
    resultado = produccion.entrenar_produccion(df, "h", origenes_calibracion=calibracion, log=lambda *_: None)
    version = resultado["version"]
    campeona = {"pesos": version["pesos"], "escalador": version["escalador"], "config": version["config"]}

    evaluacion = produccion.evaluar_campeon_retador(resultado, campeona)
    assert evaluacion["origen"] == "2025-T3"
    assert evaluacion["ventana"] == ["2025-T4", "2026-T1", "2026-T2", "2026-T3"]
    assert evaluacion["n_pares"] > 0
    assert evaluacion["puntaje_campeona"] is not None
    assert evaluacion["puntaje_retadora"] is not None
    assert evaluacion["puntaje_naive"] is not None

    sin_campeona = produccion.evaluar_campeon_retador(resultado, None)
    assert sin_campeona["puntaje_campeona"] is None
