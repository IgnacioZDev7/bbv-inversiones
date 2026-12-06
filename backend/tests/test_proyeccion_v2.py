"""Pruebas de la red de proyección v2: mapeo de cuentas entre esquemas de
códigos, inferencia del cierre fiscal, desacumulación de la utilidad,
features nuevas (canales exógenos y estáticos) y su paso por ventanas,
escalado y redes."""
import math

import numpy as np
import pandas as pd
import pytest

from ml.proyeccion import caracteristicas, cierres, cuentas, datos, ventanas
from ml.proyeccion.escalado import EscaladorRobusto

I = datos.indice_trimestre
NAN = float("nan")


# ---------------------------------------------------------------------------
# Mapeo de cuentas entre esquemas (5 y 7 dígitos)
# ---------------------------------------------------------------------------

CUENTAS_5 = [
    ("11100", "Disponibilidades", 10.0),
    ("12400", "Activo Fijo Neto", 90.0),
    ("21200", "Deudas Bancarias y Financieras a Corto Plazo", 20.0),
    ("22200", "Deudas Bancarias y Financieras a Largo Plazo", 30.0),
    ("31000", "Capital Pagado", 45.0),
    ("39000", "Resultados de la Gestión", 5.0),
]

CUENTAS_7 = [
    ("1010000", "Disponibilidades", 10.0),
    ("1110000", "Activo Fijo Neto", 90.0),
    ("2020000", "Deudas Bancarias y Financieras a Corto Plazo", 50.0),
    ("3010000", "Capital Pagado", 45.0),
    ("3090000", "Resultados de la Gestión", 5.0),
]


def test_esquema_es_el_largo_dominante_de_los_codigos():
    assert cuentas.esquema([c for c, _, _ in CUENTAS_5]) == 5
    assert cuentas.esquema([c for c, _, _ in CUENTAS_7]) == 7
    assert cuentas.esquema(["1110", "1130", "21200"]) == 4


def test_mapeo_en_esquema_de_5_digitos():
    valores = cuentas.mapear_cuentas(CUENTAS_5, activo=100.0, pasivo=50.0, patrimonio=50.0)
    assert valores["esquema"] == 5
    assert valores["cuentas_completas"] == 1
    assert valores["disponibilidades"] == 10.0
    assert valores["deudas_bancarias_cp"] == 20.0
    assert valores["deudas_bancarias_lp"] == 30.0
    assert valores["resultados_gestion"] == 5.0


def test_mapeo_en_esquema_de_7_digitos_y_cuenta_ausente_vale_cero_si_el_reporte_cuadra():
    valores = cuentas.mapear_cuentas(CUENTAS_7, activo=100.0, pasivo=50.0, patrimonio=50.0)
    assert valores["esquema"] == 7
    assert valores["deudas_bancarias_cp"] == 50.0
    assert valores["deudas_bancarias_lp"] == 0.0  # no figura y las cuentas suman los totales
    assert valores["resultados_gestion"] == 5.0


def test_cuenta_ausente_queda_sin_dato_si_el_reporte_no_cuadra():
    incompleto = [c for c in CUENTAS_7 if c[0] != "1110000"]  # falta el activo fijo
    valores = cuentas.mapear_cuentas(incompleto, activo=100.0, pasivo=50.0, patrimonio=50.0)
    assert valores["cuentas_completas"] == 0
    assert math.isnan(valores["deudas_bancarias_lp"])
    assert valores["deudas_bancarias_cp"] == 50.0  # la que figura se usa igual


def test_codigo_con_otro_nombre_no_se_mapea():
    raras = [("39000", "Reservas", 5.0) if c == "39000" else (c, n, v) for c, n, v in CUENTAS_5]
    valores = cuentas.mapear_cuentas(raras, activo=100.0, pasivo=50.0, patrimonio=50.0)
    assert math.isnan(valores["resultados_gestion"])


def test_nombre_se_reconoce_sin_tildes_ni_mayusculas_y_con_erratas_de_origen():
    con_errata = [
        ("21200", "Deudas Bancarias y Finanieras a Corto Plazo", 20.0) if c == "21200" else (c, n, v)
        for c, n, v in CUENTAS_5
    ]
    valores = cuentas.mapear_cuentas(con_errata, activo=100.0, pasivo=50.0, patrimonio=50.0)
    assert valores["deudas_bancarias_cp"] == 20.0
    assert cuentas.coincide_nombre("RESULTADOS DE LA GESTION", "resultados_gestion")


def test_esquema_sin_equivalencia_no_se_mapea():
    publico = [("1110", "Disponible", 10.0), ("1230", "Activo Fijo", 90.0), ("3150", "Resultados", 5.0),
               ("2230", "Deuda Pública", 50.0), ("3110", "Capital", 45.0)]
    valores = cuentas.mapear_cuentas(publico, activo=100.0, pasivo=50.0, patrimonio=50.0)
    assert valores["esquema"] == 4
    for campo in cuentas.CAMPOS_CUENTAS:
        assert math.isnan(valores[campo])


@pytest.mark.django_db
def test_extraccion_v2_mapea_cuentas_de_reportes_procesados():
    from apps.financials.models import CuentaReporte, Empresa, ReporteFinanciero, SectorEmpresa

    sector = SectorEmpresa.objects.create(nombre="Industrial")
    empresa = Empresa.objects.create(nombre="Din", codigo_bbv="DIN", sector=sector)
    totales = {"total_activo": 100.0, "total_pasivo": 50.0, "total_patrimonio": 50.0}
    casos = ((2023, 4, "PROCESADO", CUENTAS_5), (2024, 1, "PROCESADO", CUENTAS_7), (2024, 2, "REVISION", CUENTAS_7))
    for gestion, trimestre, estado, lista in casos:
        reporte = ReporteFinanciero.objects.create(
            empresa=empresa, gestion=gestion, tipo_periodo="TRIMESTRAL", trimestre=trimestre,
            url_pdf="https://x.test/a.pdf", estado_procesamiento=estado, datos_extraidos_json=totales,
        )
        for codigo, nombre, valor in lista:
            CuentaReporte.objects.create(reporte=reporte, codigo=codigo, nombre=nombre, valor=valor)
    df = cuentas.extraer_snapshot_cuentas()
    assert list(df.columns) == cuentas.COLUMNAS_SNAPSHOT_V2
    assert df["trimestre"].tolist() == [4, 1]
    assert df["esquema"].tolist() == [5, 7]
    assert df["deudas_bancarias_lp"].tolist() == [30.0, 0.0]
    assert df["resultados_gestion"].tolist() == [5.0, 5.0]
    assert df.iloc[0]["activo"] == 100.0


def test_snapshot_v2_ida_y_vuelta_con_hash_estable(tmp_path):
    filas = [
        {"empresa": "DIN", "sector": "Industrial", "gestion": 2024, "trimestre": t, "activo": 100.0 + t,
         "pasivo": 50.0, "patrimonio": 50.0 + t, "esquema": 7, "cuentas_completas": 1,
         "resultados_gestion": float(t), "disponibilidades": 10.0, "deudas_bancarias_cp": NAN,
         "deudas_bancarias_lp": 0.0}
        for t in (1, 2, 3)
    ]
    df = pd.DataFrame(filas)
    hash_1 = cuentas.guardar_snapshot_cuentas(df.iloc[::-1], tmp_path / "a.csv")
    hash_2 = cuentas.guardar_snapshot_cuentas(df, tmp_path / "b.csv")
    assert hash_1 == hash_2
    leido, hash_leido = cuentas.cargar_snapshot_cuentas(tmp_path / "a.csv")
    assert hash_leido == hash_1
    assert leido["trimestre"].tolist() == [1, 2, 3]
    assert math.isnan(leido.iloc[0]["deudas_bancarias_cp"])


# ---------------------------------------------------------------------------
# Cierre fiscal: votos de reinicio del acumulado y regla de confianza
# ---------------------------------------------------------------------------

def _acumulado(desde, hasta, trimestre_reinicio, utilidad=10.0):
    """Resultados de la gestión acumulados con utilidad trimestral constante."""
    serie, acumulado = {}, 0.0
    for indice in range(desde, hasta + 1):
        if datos.trimestre_de_indice(indice)[1] == trimestre_reinicio:
            acumulado = 0.0
        acumulado += utilidad
        serie[indice] = acumulado
    return serie


def test_estadistico_de_reinicio():
    # reinicio: el acumulado (10) es chico frente a la caída (10 - 40)
    assert cierres.estadistico_reinicio(10.0, 40.0) == pytest.approx(-20.0)
    # sin reinicio: el acumulado (40) es grande frente al cambio (10)
    assert cierres.estadistico_reinicio(40.0, 30.0) == pytest.approx(30.0)


def test_votos_de_reinicio_con_cierre_a_diciembre():
    serie = _acumulado(I(2020, 1), I(2022, 4), trimestre_reinicio=1)
    votos = cierres.votos_reinicio(serie, hasta=I(2022, 4))
    # 2020 no vota: falta 2019-T4 para la transición al T1
    assert votos == {2021: 1, 2022: 1}


def test_cierre_confiable_a_marzo():
    serie = _acumulado(I(2019, 1), I(2022, 4), trimestre_reinicio=2)
    cierre = cierres.inferir_cierre(serie, hasta=I(2022, 4))
    assert cierre.trimestre_reinicio == 2
    assert cierre.mes_cierre == 3
    assert cierre.confiable
    assert cierre.n_votos == 3 and cierre.apoyo == pytest.approx(1.0)


def test_cierre_dudoso_con_votos_repartidos_o_insuficientes():
    serie = _acumulado(I(2019, 4), I(2020, 4), trimestre_reinicio=3)
    assert cierres.inferir_cierre(serie, hasta=I(2020, 4)).confiable is False  # un solo voto
    # tres años con reinicio en trimestres distintos (T1, T2 y T3)
    valores = [40, 10, 20, 30, 40, 50, 10, 20, 30, 40, 50, 10, 20]
    repartida = {I(2018, 4) + k: float(v) for k, v in enumerate(valores)}
    assert cierres.votos_reinicio(repartida, hasta=I(2021, 4)) == {2019: 1, 2020: 2, 2021: 3}
    cierre = cierres.inferir_cierre(repartida, hasta=I(2021, 4))
    assert cierre.n_votos == 3
    assert cierre.confiable is False


def test_regla_de_confianza_exige_dos_tercios():
    votos = {2019: 2, 2020: 2, 2021: 1}
    assert cierres.decidir_cierre(votos).confiable  # 2/3
    votos = {2019: 2, 2020: 2, 2021: 1, 2022: 4}
    assert not cierres.decidir_cierre(votos).confiable  # 2/4


def test_inferencia_no_usa_datos_posteriores_al_corte():
    serie = _acumulado(I(2019, 1), I(2022, 4), trimestre_reinicio=1)
    otra = dict(serie)
    otra.update(_acumulado(I(2023, 1), I(2026, 4), trimestre_reinicio=3))
    assert cierres.inferir_cierre(serie, hasta=I(2022, 4)) == cierres.inferir_cierre(otra, hasta=I(2022, 4))


def test_un_anio_sin_caida_no_vota():
    serie = {I(2020, 4): 0.0, I(2021, 1): 0.0, I(2021, 2): 0.0, I(2021, 3): 0.0, I(2021, 4): 0.0}
    assert cierres.votos_reinicio(serie, hasta=I(2021, 4)) == {}


def test_desacumulacion_a_utilidad_trimestral():
    serie = _acumulado(I(2020, 2), I(2021, 4), trimestre_reinicio=2, utilidad=7.0)
    del serie[I(2021, 1)]  # hueco
    utilidad = cierres.utilidad_trimestral(serie, trimestre_reinicio=2)
    assert utilidad[I(2020, 2)] == pytest.approx(7.0)  # q1 = acumulado
    assert utilidad[I(2020, 3)] == pytest.approx(7.0)  # acum_k - acum_{k-1}
    assert I(2021, 1) not in utilidad
    assert utilidad[I(2021, 2)] == pytest.approx(7.0)  # reinicio: no necesita el anterior
    assert I(2021, 3) in utilidad and utilidad[I(2021, 3)] == pytest.approx(7.0)
    # primer trimestre de la serie que no es de reinicio: sin anterior, no hay utilidad
    assert I(2020, 1) not in cierres.utilidad_trimestral({I(2020, 1): 5.0}, trimestre_reinicio=2)


def test_posicion_fiscal():
    # cierre a marzo: el T2 calendario es el 1er trimestre del año fiscal
    assert cierres.posicion_fiscal(I(2026, 2), trimestre_reinicio=2) == 1
    assert cierres.posicion_fiscal(I(2026, 1), trimestre_reinicio=2) == 4
    assert cierres.posicion_fiscal(I(2026, 1), trimestre_reinicio=1) == 1


# ---------------------------------------------------------------------------
# Panel v2: canales exógenos y estáticos, calculados con datos <= origen
# ---------------------------------------------------------------------------

def _filas_v2(empresa, desde, hasta, trimestre_reinicio, utilidad=10.0, sector="Industrial", paso=0.05):
    acumulado = _acumulado(desde, hasta, trimestre_reinicio, utilidad)
    filas = []
    for k, indice in enumerate(range(desde, hasta + 1)):
        gestion, trimestre = datos.trimestre_de_indice(indice)
        activo = 1000.0 * math.exp(paso * k)
        filas.append({
            "empresa": empresa, "sector": sector, "gestion": gestion, "trimestre": trimestre,
            "activo": activo, "pasivo": 0.4 * activo, "patrimonio": 0.6 * activo, "esquema": 5,
            "cuentas_completas": 1, "resultados_gestion": acumulado[indice],
            "disponibilidades": 0.1 * activo, "deudas_bancarias_cp": 0.05 * activo,
            "deudas_bancarias_lp": 0.15 * activo,
        })
    return filas


def test_canales_con_cierre_confiable_usan_utilidad_trimestral():
    df = pd.DataFrame(_filas_v2("DIN", I(2018, 1), I(2022, 4), trimestre_reinicio=2))
    panel = caracteristicas.construir_panel_v2(df, origen=I(2022, 4))
    e = panel.fila("DIN")
    assert panel.cierres[e].confiable and panel.cierres[e].trimestre_reinicio == 2
    pos = panel.posicion(I(2022, 3))
    canales = dict(zip(caracteristicas.CANALES, panel.canales[e, pos]))
    patrimonio = panel.niveles[e, pos, 2]
    # utilidad del trimestre (10) sobre el patrimonio del mismo trimestre
    assert canales["rentabilidad"] == pytest.approx(10.0 / patrimonio)
    assert canales["disponibilidades"] == pytest.approx(0.10)  # sobre el activo
    patrimonio_ant = panel.niveles[e, pos - 1, 2]
    # 2022-T3 es el 2.º trimestre fiscal: acumulado 20 frente a 10 del anterior
    assert canales["cambio_resultado"] == pytest.approx(20.0 / patrimonio - 10.0 / patrimonio_ant)


def test_deudas_bancarias_no_son_un_canal():
    # el contenido de la cuenta cambia entre los esquemas de 5 y 7 dígitos
    # (en 5 dígitos algunas empresas incluyen ahí las emisiones de valores)
    assert caracteristicas.CANALES == ("rentabilidad", "cambio_resultado", "disponibilidades")


def test_canales_con_cierre_dudoso_usan_el_acumulado_y_marcan_la_inferencia():
    filas = _filas_v2("FAN", I(2021, 4), I(2022, 4), trimestre_reinicio=3)  # un solo voto
    panel = caracteristicas.construir_panel_v2(pd.DataFrame(filas), origen=I(2022, 4))
    e = panel.fila("FAN")
    assert not panel.cierres[e].confiable
    pos = panel.posicion(I(2022, 2))
    patrimonio = panel.niveles[e, pos, 2]
    assert panel.canales[e, pos, 0] == pytest.approx(filas[2]["resultados_gestion"] / patrimonio)
    estaticos = panel.estaticos(e, I(2022, 4))
    # posición = trimestre calendario de O+1 (T1) y marca de inferencia dudosa
    np.testing.assert_array_equal(estaticos, [1, 0, 0, 0, 1])


def test_estaticos_con_cierre_confiable_dan_la_posicion_fiscal_de_o_mas_1():
    df = pd.DataFrame(_filas_v2("DIN", I(2018, 1), I(2022, 4), trimestre_reinicio=2))
    panel = caracteristicas.construir_panel_v2(df, origen=I(2022, 4))
    # O+1 = 2023-T1 es el 4.º trimestre de un año fiscal que empieza en T2
    np.testing.assert_array_equal(panel.estaticos(panel.fila("DIN"), I(2022, 4)), [0, 0, 0, 1, 0])


def test_panel_v2_infiere_el_cierre_solo_con_datos_hasta_el_origen():
    antes = _filas_v2("DIN", I(2018, 1), I(2022, 4), trimestre_reinicio=2)
    despues = _filas_v2("DIN", I(2023, 1), I(2026, 3), trimestre_reinicio=4)
    panel = caracteristicas.construir_panel_v2(pd.DataFrame(antes + despues), origen=I(2022, 4))
    solo_antes = caracteristicas.construir_panel_v2(pd.DataFrame(antes), origen=I(2022, 4))
    assert panel.cierres[0] == solo_antes.cierres[0]
    hasta = solo_antes.posicion(I(2022, 4))
    np.testing.assert_array_equal(panel.canales[:, :hasta + 1], solo_antes.canales[:, :hasta + 1])


def test_panel_v2_conserva_niveles_y_variaciones_del_panel_v1():
    df = pd.DataFrame(_filas_v2("DIN", I(2018, 1), I(2022, 4), trimestre_reinicio=1))
    v1 = datos.construir_panel(df)
    v2 = caracteristicas.construir_panel_v2(df, origen=I(2022, 4))
    np.testing.assert_array_equal(v1.niveles, v2.niveles)
    np.testing.assert_array_equal(v1.variaciones, v2.variaciones)


# ---------------------------------------------------------------------------
# Ventanas, escalado y redes con features nuevas
# ---------------------------------------------------------------------------

def test_ventanas_v2_llevan_canales_y_estaticos_y_no_cruzan_canales_faltantes():
    filas = _filas_v2("DIN", I(2018, 1), I(2022, 4), trimestre_reinicio=1)
    faltante = I(2020, 2)
    for fila in filas:
        if datos.indice_trimestre(fila["gestion"], fila["trimestre"]) == faltante:
            fila["disponibilidades"] = NAN
    panel = caracteristicas.construir_panel_v2(pd.DataFrame(filas), origen=I(2022, 4))
    v = ventanas.construir_ventanas(panel, ventana=4, horizonte=4)
    assert v.exogenas.shape[1:] == (4, len(caracteristicas.CANALES))
    assert v.estaticos.shape[1] == caracteristicas.N_ESTATICOS
    assert np.all(np.isfinite(v.exogenas))
    for origen in v.origen:
        assert not (origen - 3 <= faltante <= origen)


def test_ventanas_v1_no_cambian_sin_canales():
    filas = _filas_v2("DIN", I(2018, 1), I(2022, 4), trimestre_reinicio=1)
    panel = datos.construir_panel(pd.DataFrame(filas))
    v = ventanas.construir_ventanas(panel, ventana=4, horizonte=4)
    assert v.exogenas.shape == (len(v), 4, 0)
    assert v.estaticos.shape == (len(v), 0)


def test_escalador_ajusta_canales_exogenos_solo_si_existen():
    filas = _filas_v2("DIN", I(2018, 1), I(2022, 4), trimestre_reinicio=1)
    panel_v1 = datos.construir_panel(pd.DataFrame(filas))
    escalador_v1 = EscaladorRobusto().ajustar(ventanas.construir_ventanas(panel_v1, 4, 4))
    assert set(escalador_v1.a_dict()) == {"tipo", "centro", "escala"}

    panel = caracteristicas.construir_panel_v2(pd.DataFrame(filas), origen=I(2022, 4))
    v = ventanas.construir_ventanas(panel, 4, 4)
    escalador = EscaladorRobusto().ajustar(v)
    np.testing.assert_allclose(escalador.centro_exogenas, np.nanmedian(v.exogenas.reshape(-1, len(caracteristicas.CANALES)), axis=0))
    copia = EscaladorRobusto.desde_dict(escalador.a_dict())
    np.testing.assert_allclose(copia.transformar_exogenas(v.exogenas), escalador.transformar_exogenas(v.exogenas))


def test_nombre_de_configuracion_sin_calendario():
    from ml.proyeccion import modelos

    assert modelos.Configuracion("mlp", 6, 64).nombre == "mlp_v6_o64"
    assert modelos.Configuracion("mlp", 6, 64, calendario=False).nombre == "mlp_v6_o64_sincal"


@pytest.mark.parametrize("tipo", ["mlp", "gru"])
@pytest.mark.parametrize("calendario", [True, False])
def test_red_v2_es_determinista_y_usa_las_features_nuevas(tipo, calendario):
    from ml.proyeccion import modelos

    filas = (_filas_v2("DIN", I(2015, 1), I(2020, 4), trimestre_reinicio=2)
             + _filas_v2("FAN", I(2015, 1), I(2020, 4), trimestre_reinicio=1, sector="Comercio", paso=0.02))
    panel = caracteristicas.construir_panel_v2(pd.DataFrame(filas), origen=I(2019, 4))
    config = modelos.Configuracion(tipo, 4, 8, calendario=calendario)
    entrenamiento = ventanas.ventanas_entrenamiento(panel, I(2019, 4), 4, 4)
    pronostico = ventanas.ventanas_pronostico(panel, I(2019, 4), 4, 4)
    escalador = EscaladorRobusto().ajustar(entrenamiento)
    salidas = []
    for _ in range(2):
        red, _ = modelos.entrenar(config, entrenamiento, escalador, 2, 4, semilla=7, epocas=3)
        salidas.append(modelos.predecir([red], pronostico, escalador, 2))
    assert salidas[0].shape == (2, 4, 3)
    np.testing.assert_array_equal(salidas[0], salidas[1])
    # cambiar un canal exógeno cambia la predicción: la red lo usa
    alterado = ventanas.Ventanas(**{**pronostico.__dict__, "exogenas": pronostico.exogenas + 1.0})
    assert not np.allclose(modelos.predecir([red], alterado, escalador, 2), salidas[1])
