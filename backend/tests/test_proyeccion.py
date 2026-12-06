"""Pruebas de la preparación de datos, referencias, métricas y evaluación de la
red neuronal de proyección (backend/ml/proyeccion)."""
import math

import numpy as np
import pandas as pd
import pytest

from ml.proyeccion import datos, metricas, referencias, ventanas
from ml.proyeccion.escalado import EscaladorRobusto
from ml.proyeccion.evaluacion import calcular_metricas_origen, empresas_evaluables

I = datos.indice_trimestre


def _fila(empresa, gestion, trimestre, activo, pasivo, patrimonio, sector="Industrial"):
    return {
        "empresa": empresa, "sector": sector, "gestion": gestion, "trimestre": trimestre,
        "activo": activo, "pasivo": pasivo, "patrimonio": patrimonio,
    }


def _serie(empresa, desde, hasta, sector="Industrial", huecos=(), base=100.0, paso=0.1):
    """Serie trimestral creciente de `desde` a `hasta` (índices), sin los huecos."""
    filas = []
    for k, indice in enumerate(range(desde, hasta + 1)):
        if indice in huecos:
            continue
        gestion, trimestre = datos.trimestre_de_indice(indice)
        nivel = base * math.exp(paso * k)
        filas.append(_fila(empresa, gestion, trimestre, nivel, nivel * 0.4, nivel * 0.6, sector))
    return filas


# ---------------------------------------------------------------------------
# Trimestres y universo
# ---------------------------------------------------------------------------

def test_indices_de_trimestre_son_consecutivos_y_reversibles():
    assert I(2026, 1) - I(2025, 4) == 1
    assert datos.trimestre_de_indice(I(2025, 4)) == (2025, 4)
    assert datos.etiqueta(I(2022, 4)) == "2022-T4"
    assert datos.parsear_trimestre("2023-T4") == I(2023, 4)


def test_universo_excluye_bit_y_cjn_pero_conserva_agu_y_msc():
    df = pd.DataFrame([
        _fila("BIT", 2024, 1, 1, 1, 1), _fila("CJN", 2024, 1, 1, 1, 1),
        _fila("AGU", 2020, 1, 1, 1, 1), _fila("MSC", 2024, 1, 1, 1, 1),
        _fila("DIN", 2024, 1, 1, 1, 1),
    ])
    assert set(datos.filtrar_universo(df)["empresa"]) == {"AGU", "MSC", "DIN"}


def test_agu_y_msc_no_se_evaluan_en_2026():
    assert not datos.es_evaluable("AGU", I(2026, 1))
    assert not datos.es_evaluable("MSC", I(2026, 3))
    assert datos.es_evaluable("MSC", I(2024, 2))
    assert datos.es_evaluable("DIN", I(2026, 1))
    assert not datos.es_evaluable("BIT", I(2024, 2))


def test_empresas_evaluables_en_origen_2025_t4_excluyen_agu_y_msc():
    filas = []
    for codigo in ("DIN", "MSC", "AGU"):
        filas += _serie(codigo, I(2023, 1), I(2026, 3))
    panel = datos.construir_panel(pd.DataFrame(filas))
    evaluables = empresas_evaluables(panel, I(2025, 4), ventana=4)
    assert [panel.empresas[e] for e in evaluables] == ["DIN"]


# ---------------------------------------------------------------------------
# Panel y variaciones logarítmicas
# ---------------------------------------------------------------------------

def test_variacion_logaritmica_y_huecos():
    df = pd.DataFrame(_serie("DIN", I(2020, 1), I(2020, 4), huecos={I(2020, 3)}))
    panel = datos.construir_panel(df)
    e = panel.fila("DIN")
    var = panel.variaciones[e, :, 0]
    assert np.isnan(var[0])  # no hay trimestre anterior
    assert var[1] == pytest.approx(0.1)
    assert np.isnan(var[2]) and np.isnan(var[3])  # el hueco corta las dos variaciones


def test_valor_no_positivo_anula_solo_esa_variable():
    filas = _serie("DIN", I(2020, 1), I(2020, 3))
    filas[1]["patrimonio"] = -5.0
    panel = datos.construir_panel(pd.DataFrame(filas))
    e = panel.fila("DIN")
    assert np.isfinite(panel.variaciones[e, 1, 0])  # activo sigue
    assert np.isnan(panel.variaciones[e, 1, 2]) and np.isnan(panel.variaciones[e, 2, 2])
    assert datos.contar_variaciones_no_positivas(panel) == {"activo": 0, "pasivo": 0, "patrimonio": 2}


def test_snapshot_ida_y_vuelta_con_hash_estable(tmp_path):
    df = pd.DataFrame(_serie("DIN", I(2020, 1), I(2020, 4)) + _serie("FAN", I(2020, 1), I(2020, 2)))
    ruta = tmp_path / "snap.csv"
    hash_1 = datos.guardar_snapshot(df.sample(frac=1, random_state=3), ruta)
    hash_2 = datos.guardar_snapshot(df, tmp_path / "otro.csv")
    assert hash_1 == hash_2  # orden de filas canónico
    leido, hash_leido = datos.cargar_snapshot(ruta)
    assert hash_leido == hash_1
    assert len(leido) == len(df)
    assert leido["activo"].tolist() == pytest.approx(df.sort_values(["empresa", "gestion", "trimestre"])["activo"].tolist())


@pytest.mark.django_db
def test_extraccion_usa_solo_reportes_procesados():
    from apps.financials.models import Empresa, ReporteFinanciero, SectorEmpresa

    sector = SectorEmpresa.objects.create(nombre="Industrial")
    empresa = Empresa.objects.create(nombre="Din", codigo_bbv="DIN", sector=sector)
    totales = {"total_activo": 10.0, "total_pasivo": 4.0, "total_patrimonio": 6.0}
    for trimestre, estado in ((1, "PROCESADO"), (2, "REVISION"), (3, "ERROR"), (4, "PROCESADO")):
        ReporteFinanciero.objects.create(
            empresa=empresa, gestion=2024, tipo_periodo="TRIMESTRAL", trimestre=trimestre,
            url_pdf="https://x.test/a.pdf", estado_procesamiento=estado, datos_extraidos_json=totales,
        )
    df = datos.extraer_snapshot()
    assert df["trimestre"].tolist() == [1, 4]
    assert df.iloc[0]["sector"] == "Industrial"
    assert df.iloc[0]["activo"] == 10.0


# ---------------------------------------------------------------------------
# Ventanas
# ---------------------------------------------------------------------------

def test_ventanas_no_cruzan_huecos():
    hueco = I(2021, 3)
    df = pd.DataFrame(_serie("DIN", I(2020, 1), I(2022, 4), huecos={hueco}))
    panel = datos.construir_panel(df)
    v = ventanas.construir_ventanas(panel, ventana=4, horizonte=4)
    assert len(v) > 0
    for n in range(len(v)):
        origen = int(v.origen[n])
        # rezagos: variaciones de origen-3..origen, que usan niveles origen-4..origen
        assert not (origen - 4 <= hueco <= origen)
        assert np.all(np.isfinite(v.rezagos[n]))
        for h in range(1, 5):
            if origen < hueco <= origen + h:
                assert np.all(np.isnan(v.objetivos[n, h - 1]))
            if origen + h == hueco + 1:
                assert np.all(np.isnan(v.objetivos[n, h - 1]))


def test_objetivos_se_enmascaran_despues_del_corte():
    panel = datos.construir_panel(pd.DataFrame(_serie("DIN", I(2018, 1), I(2022, 4))))
    corte = I(2021, 2)
    v = ventanas.construir_ventanas(panel, ventana=4, horizonte=4, corte_objetivo=corte, requiere_objetivo=True)
    for n in range(len(v)):
        for h in range(1, 5):
            if v.origen[n] + h > corte:
                assert np.all(np.isnan(v.objetivos[n, h - 1]))
    assert v.origen.max() == corte - 1


def test_particion_interna_respeta_el_origen():
    panel = datos.construir_panel(pd.DataFrame(_serie("DIN", I(2015, 1), I(2026, 3))))
    origen = I(2024, 4)
    entrenamiento, validacion = ventanas.particion_interna(panel, origen, ventana=4, horizonte=4)
    # entrenamiento: ningún objetivo después de O-4
    for n in range(len(entrenamiento)):
        for h in range(1, 5):
            if entrenamiento.origen[n] + h > origen - 4:
                assert np.all(np.isnan(entrenamiento.objetivos[n, h - 1]))
    # validación: orígenes O-4..O-1 y objetivos solo hasta O
    assert set(validacion.origen.tolist()) == set(range(origen - 4, origen))
    for n in range(len(validacion)):
        for h in range(1, 5):
            if validacion.origen[n] + h > origen:
                assert np.all(np.isnan(validacion.objetivos[n, h - 1]))
    final = ventanas.ventanas_entrenamiento(panel, origen, ventana=4, horizonte=4)
    assert final.origen.max() == origen - 1


def test_ventana_de_pronostico_no_trae_objetivos():
    panel = datos.construir_panel(pd.DataFrame(_serie("DIN", I(2015, 1), I(2026, 3))))
    v = ventanas.ventanas_pronostico(panel, I(2025, 4), ventana=4, horizonte=4)
    assert v.origen.tolist() == [I(2025, 4)]
    assert np.all(np.isnan(v.objetivos))
    assert v.trimestre_objetivo.tolist() == [1]


# ---------------------------------------------------------------------------
# Escalado
# ---------------------------------------------------------------------------

def test_escalador_se_ajusta_solo_con_entrenamiento():
    panel = datos.construir_panel(pd.DataFrame(
        _serie("DIN", I(2015, 1), I(2026, 3), paso=0.05) + _serie("FAN", I(2015, 1), I(2026, 3), paso=0.02)
    ))
    origen = I(2024, 4)
    entrenamiento, validacion = ventanas.particion_interna(panel, origen, ventana=4, horizonte=4)
    escalador = EscaladorRobusto().ajustar(entrenamiento)

    # Alterar los datos de validación no cambia el escalador.
    validacion.rezagos[:] = 1000.0
    validacion.objetivos[:] = -1000.0
    otro = EscaladorRobusto().ajustar(entrenamiento)
    np.testing.assert_allclose(escalador.centro, otro.centro)
    np.testing.assert_allclose(escalador.escala, otro.escala)

    # El centro es la mediana de los valores de entrenamiento por variable.
    valores = np.concatenate([
        entrenamiento.rezagos.reshape(-1, 3),
        entrenamiento.objetivos.reshape(-1, 3),
    ])
    np.testing.assert_allclose(escalador.centro, np.nanmedian(valores, axis=0))


def test_escalador_transforma_e_invierte():
    v = ventanas.Ventanas(
        rezagos=np.array([[[0.0, 1.0, 2.0], [1.0, 3.0, 2.0]], [[2.0, 5.0, 4.0], [3.0, 7.0, 4.0]]]),
        objetivos=np.full((2, 1, 3), np.nan), empresa=np.zeros(2, int), sector=np.zeros(2, int),
        origen=np.zeros(2, int), trimestre_objetivo=np.ones(2, int),
    )
    escalador = EscaladorRobusto().ajustar(v)
    x = np.array([[0.5, 2.0, 3.0]])
    np.testing.assert_allclose(escalador.invertir(escalador.transformar(x)), x)
    assert escalador.escala[2] > 0  # variable sin dispersión no divide por cero
    copia = EscaladorRobusto.desde_dict(escalador.a_dict())
    np.testing.assert_allclose(copia.centro, escalador.centro)


# ---------------------------------------------------------------------------
# Referencias (casos a mano)
# ---------------------------------------------------------------------------

ULTIMAS = np.array([
    [0.10, 0.20, 0.00],   # O-3
    [0.00, -0.10, 0.10],  # O-2
    [0.20, 0.10, 0.10],   # O-1
    [0.10, 0.20, 0.20],   # O
])


def test_referencia_naive():
    pred = referencias.naive(ULTIMAS, 3)
    np.testing.assert_allclose(pred, np.zeros((3, 3)))
    niveles = referencias.niveles_desde_variaciones(np.array([100.0, 40.0, 60.0]), pred)
    np.testing.assert_allclose(niveles, [[100.0, 40.0, 60.0]] * 3)


def test_referencia_naive_estacional():
    pred = referencias.naive_estacional(ULTIMAS, 5)
    np.testing.assert_allclose(pred[0], ULTIMAS[0])  # O+1 copia O-3
    np.testing.assert_allclose(pred[3], ULTIMAS[3])  # O+4 copia O
    np.testing.assert_allclose(pred[4], ULTIMAS[0])  # O+5 repite el ciclo
    niveles = referencias.niveles_desde_variaciones(np.array([100.0, 100.0, 100.0]), pred[:2])
    np.testing.assert_allclose(niveles[1, 0], 100.0 * math.exp(0.10 + 0.00))


def test_referencia_promedio_de_las_ultimas_4():
    pred = referencias.promedio_ultimas(ULTIMAS, 2)
    np.testing.assert_allclose(pred[0], [0.1, 0.1, 0.1])
    np.testing.assert_allclose(pred[1], [0.1, 0.1, 0.1])
    niveles = referencias.niveles_desde_variaciones(np.array([100.0, 100.0, 100.0]), pred)
    np.testing.assert_allclose(niveles[1], 100.0 * math.exp(0.2))


def test_referencias_sin_dato_no_inventan():
    ultimas = ULTIMAS.copy()
    ultimas[1, 2] = np.nan
    assert np.isnan(referencias.promedio_ultimas(ultimas, 1)[0, 2])
    estacional = referencias.naive_estacional(ultimas, 4)
    assert np.isnan(estacional[1, 2]) and np.isfinite(estacional[0, 2])
    assert np.isfinite(referencias.promedio_ultimas(ultimas, 1)[0, 0])


# ---------------------------------------------------------------------------
# Métricas y criterio
# ---------------------------------------------------------------------------

def test_mae():
    assert metricas.mae([1.0, 2.0, 4.0], [2.0, 2.0, 1.0]) == pytest.approx(4 / 3)
    assert math.isnan(metricas.mae([], []))


def test_smape_en_porcentaje_y_cero_sobre_cero():
    # |100-110| / ((100+110)/2) = 9.5238 %; 0 vs 0 aporta 0
    assert metricas.smape([100.0, 0.0], [110.0, 0.0]) == pytest.approx((200 * 10 / 210) / 2)
    assert metricas.smape([50.0], [-50.0]) == pytest.approx(200.0)


def test_veredicto_principal_y_mayoria_de_robustez():
    mae = {
        "2025-T4": {"red": 0.05, "naive": 0.06, "naive_estacional": 0.08, "promedio_4": 0.07},
        "2022-T4": {"red": 0.05, "naive": 0.04, "naive_estacional": 0.08, "promedio_4": 0.07},
        "2023-T4": {"red": 0.03, "naive": 0.04, "naive_estacional": 0.08, "promedio_4": 0.07},
        "2024-T4": {"red": 0.03, "naive": 0.05, "naive_estacional": 0.04, "promedio_4": 0.07},
    }
    resultado = metricas.veredicto(mae, "2025-T4", ["2022-T4", "2023-T4", "2024-T4"])
    assert resultado["cumple"] is True
    assert resultado["robustez_ganados"] == 2
    assert resultado["detalle"]["2024-T4"]["mejor_referencia"] == "naive_estacional"

    mae["2025-T4"]["red"] = 0.06  # empate con la mejor referencia: no mejora
    assert metricas.veredicto(mae, "2025-T4", ["2022-T4", "2023-T4", "2024-T4"])["cumple"] is False


def test_metricas_usan_el_mismo_conjunto_de_pares_para_todos_los_modelos():
    filas = (
        _serie("DIN", I(2024, 1), I(2026, 3), paso=0.1)
        + _serie("FAN", I(2024, 1), I(2026, 3), paso=0.0, sector="Comercio")
    )
    panel = datos.construir_panel(pd.DataFrame(filas))
    origen = I(2025, 4)
    din, fan = panel.fila("DIN"), panel.fila("FAN")
    predicciones = {
        "red": {din: np.full((4, 3), 0.1), fan: np.full((4, 3), 0.0)},
        # la referencia no tiene predicción de FAN: FAN sale para todos
        "naive": {din: np.zeros((4, 3)), fan: np.full((4, 3), np.nan)},
    }
    resultado = calcular_metricas_origen(panel, origen, predicciones, horizonte=4)
    celda_red = resultado["red"]["1"]["activo"]
    celda_naive = resultado["naive"]["1"]["activo"]
    assert celda_red["n_variacion"] == celda_naive["n_variacion"] == 1
    assert celda_red["mae_variacion"] == pytest.approx(0.0)
    assert celda_naive["mae_variacion"] == pytest.approx(0.1)
    # nivel real de DIN en 2026-T1 = nivel del origen * e^0.1; en Bs = miles * 1000
    nivel_origen = panel.niveles[din, panel.posicion(origen), 0]
    assert celda_naive["mae_nivel_bs"] == pytest.approx(1000 * nivel_origen * (math.exp(0.1) - 1))
    # 2026-T4 no existe: el horizonte 4 no tiene pares
    assert resultado["red"]["4"]["activo"]["n_variacion"] == 0


# ---------------------------------------------------------------------------
# Redes: determinismo y forma de la salida
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("tipo", ["mlp", "gru"])
def test_red_es_determinista_con_semilla_fija(tipo):
    from ml.proyeccion import modelos

    panel = datos.construir_panel(pd.DataFrame(
        _serie("DIN", I(2015, 1), I(2020, 4), paso=0.05)
        + _serie("FAN", I(2015, 1), I(2020, 4), paso=0.02, sector="Comercio")
    ))
    config = modelos.Configuracion(tipo, 4, 8)
    entrenamiento = ventanas.ventanas_entrenamiento(panel, I(2019, 4), 4, 4)
    pronostico = ventanas.ventanas_pronostico(panel, I(2019, 4), 4, 4)
    escalador = EscaladorRobusto().ajustar(entrenamiento)
    salidas = []
    for _ in range(2):
        red, epocas = modelos.entrenar(config, entrenamiento, escalador, 2, 4, semilla=7, epocas=3)
        salidas.append(modelos.predecir([red], pronostico, escalador, 2))
    assert epocas == 3
    assert salidas[0].shape == (2, 4, 3)
    np.testing.assert_array_equal(salidas[0], salidas[1])
