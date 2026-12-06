"""Backtesting por origen: selección con validación interna, reentrenamiento,
pronóstico, referencias, métricas, bandas y veredicto del criterio."""
import time
from dataclasses import replace

import numpy as np

from . import datos, metricas, modelos, referencias, ventanas
from .escalado import EscaladorRobusto

HORIZONTE = 4
ORIGEN_PRINCIPAL = "2025-T4"
ORIGENES_ROBUSTEZ = ("2022-T4", "2023-T4", "2024-T4")
SEMILLA_BASE = 20261206
SEMILLAS = (SEMILLA_BASE, SEMILLA_BASE + 1, SEMILLA_BASE + 2)
CUANTILES_BANDA = (0.10, 0.90)

# Ventanas de 4 y 6 trimestres: con 8, el backtesting principal perdía 8 de
# las 44 empresas con datos (series cortas o con huecos recientes). Se decidió
# por disponibilidad de datos, antes de ver resultados de prueba.
CONFIGURACIONES = (
    modelos.Configuracion("mlp", 4, 32),
    modelos.Configuracion("mlp", 4, 64),
    modelos.Configuracion("mlp", 6, 32),
    modelos.Configuracion("mlp", 6, 64),
    modelos.Configuracion("gru", 4, 16),
    modelos.Configuracion("gru", 4, 32),
    modelos.Configuracion("gru", 6, 16),
    modelos.Configuracion("gru", 6, 32),
)
VENTANA_MAXIMA = max(c.ventana for c in CONFIGURACIONES)
MODELOS_RED = ("red", "mlp", "gru")


# ---------------------------------------------------------------------------
# Conjunto evaluado y métricas
# ---------------------------------------------------------------------------

def empresas_evaluables(panel, origen, ventana):
    """Filas del panel evaluables en este origen: la empresa se evalúa en el
    año del pronóstico (AGU/MSC no en 2026) y tiene una ventana completa de
    `ventana` variaciones hasta el origen (la necesitan la red y las referencias)."""
    pos = panel.posicion(origen)
    filas = []
    for e, empresa in enumerate(panel.empresas):
        if not datos.es_evaluable(empresa, origen + 1):
            continue
        if pos - ventana + 1 < 0 or pos >= panel.variaciones.shape[1]:
            continue
        if np.all(np.isfinite(panel.variaciones[e, pos - ventana + 1:pos + 1, :])):
            filas.append(e)
    return filas


def _real(panel, arreglo, e, indice):
    pos = panel.posicion(indice)
    if pos < 0 or pos >= arreglo.shape[1]:
        return np.nan
    return arreglo[e, pos]


def calcular_metricas_origen(panel, origen, predicciones, horizonte, bandas=None):
    """`predicciones[modelo][fila] = (H, 3)` variaciones predichas.

    Para cada (h, variable) el conjunto de pares es el mismo para todos los
    modelos: empresas evaluables con predicción finita en TODOS los modelos,
    valor del origen y valor real. Variación: real log(x_{O+h}/x_{O+h-1});
    nivel: x_O * exp(suma de variaciones predichas hasta h), en Bs (x1000)."""
    nombres = list(predicciones)
    filas = sorted(set.intersection(*[set(p) for p in predicciones.values()]))
    pos_origen = panel.posicion(origen)
    resultado = {m: {} for m in nombres}
    for h in range(1, horizonte + 1):
        for m in nombres:
            resultado[m][str(h)] = {}
        for v, variable in enumerate(datos.VARIABLES):
            pares_var, pares_nivel = [], []
            for e in filas:
                if not datos.es_evaluable(panel.empresas[e], origen + h):
                    continue
                nivel_origen = panel.niveles[e, pos_origen, v]
                if not np.isfinite(nivel_origen):
                    continue
                if all(np.isfinite(predicciones[m][e][h - 1, v]) for m in nombres):
                    if np.isfinite(_real(panel, panel.variaciones[:, :, v], e, origen + h)):
                        pares_var.append(e)
                if all(np.all(np.isfinite(predicciones[m][e][:h, v])) for m in nombres):
                    if np.isfinite(_real(panel, panel.niveles[:, :, v], e, origen + h)):
                        pares_nivel.append(e)
            real_var = [_real(panel, panel.variaciones[:, :, v], e, origen + h) for e in pares_var]
            real_nivel = [1000 * _real(panel, panel.niveles[:, :, v], e, origen + h) for e in pares_nivel]
            for m in nombres:
                pred_var = [predicciones[m][e][h - 1, v] for e in pares_var]
                pred_nivel = [
                    1000 * panel.niveles[e, pos_origen, v] * np.exp(np.sum(predicciones[m][e][:h, v]))
                    for e in pares_nivel
                ]
                celda = {
                    "mae_variacion": metricas.mae(real_var, pred_var),
                    "n_variacion": len(pares_var),
                    "mae_nivel_bs": metricas.mae(real_nivel, pred_nivel),
                    "smape_nivel": metricas.smape(real_nivel, pred_nivel),
                    "n_nivel": len(pares_nivel),
                }
                if bandas is not None and m == "red" and pares_nivel:
                    bajo, alto = bandas[str(h)][variable]["acumulado"]
                    dentro = [
                        np.exp(bajo) * p <= r <= np.exp(alto) * p
                        for r, p in zip(real_nivel, pred_nivel)
                    ]
                    celda["cobertura_banda"] = float(np.mean(dentro))
                resultado[m][str(h)][variable] = celda
    return resultado


def pares_variacion(panel, origen, predicciones, horizonte):
    """Pares (empresa, h, variable) de la variación con los que se calcula el
    MAE en `calcular_metricas_origen`: los mismos para todos los modelos.
    Devuelve arreglos alineados: empresa (código), h, variable (0..2), real y
    pred[modelo]."""
    nombres = list(predicciones)
    filas = sorted(set.intersection(*[set(p) for p in predicciones.values()]))
    pos_origen = panel.posicion(origen)
    lista = {"empresa": [], "h": [], "variable": [], "real": []}
    pred = {m: [] for m in nombres}
    for h in range(1, horizonte + 1):
        for v in range(len(datos.VARIABLES)):
            for e in filas:
                if not datos.es_evaluable(panel.empresas[e], origen + h):
                    continue
                if not np.isfinite(panel.niveles[e, pos_origen, v]):
                    continue
                if not all(np.isfinite(predicciones[m][e][h - 1, v]) for m in nombres):
                    continue
                real = _real(panel, panel.variaciones[:, :, v], e, origen + h)
                if not np.isfinite(real):
                    continue
                lista["empresa"].append(panel.empresas[e])
                lista["h"].append(h)
                lista["variable"].append(v)
                lista["real"].append(real)
                for m in nombres:
                    pred[m].append(predicciones[m][e][h - 1, v])
    return {
        "empresa": np.array(lista["empresa"], dtype=object),
        "h": np.array(lista["h"], dtype=int),
        "variable": np.array(lista["variable"], dtype=int),
        "real": np.array(lista["real"], dtype=float),
        "pred": {m: np.array(pred[m], dtype=float) for m in nombres},
    }


def mae_h1_promedio(metricas_origen, modelo):
    return float(np.mean([metricas_origen[modelo]["1"][v]["mae_variacion"] for v in datos.VARIABLES]))


# ---------------------------------------------------------------------------
# Bandas de incertidumbre
# ---------------------------------------------------------------------------

def calcular_bandas(prediccion_val, objetivos_val, horizonte):
    """Cuantiles 10 % y 90 % de los residuos (real - predicho) de la validación
    interna. `acumulado`: residuo de la suma de variaciones 1..h (lleva el error
    acumulado hacia el nivel); `paso`: residuo de la variación del paso h."""
    bandas = {}
    for h in range(1, horizonte + 1):
        bandas[str(h)] = {}
        for v, variable in enumerate(datos.VARIABLES):
            completos = np.all(np.isfinite(objetivos_val[:, :h, v]), axis=1)
            acumulado = (objetivos_val[completos, :h, v].sum(axis=1)
                         - prediccion_val[completos, :h, v].sum(axis=1))
            paso_ok = np.isfinite(objetivos_val[:, h - 1, v])
            paso = objetivos_val[paso_ok, h - 1, v] - prediccion_val[paso_ok, h - 1, v]
            bandas[str(h)][variable] = {
                "acumulado": [float(q) for q in np.quantile(acumulado, CUANTILES_BANDA)],
                "paso": [float(q) for q in np.quantile(paso, CUANTILES_BANDA)],
                "n": int(completos.sum()),
            }
    return bandas


# ---------------------------------------------------------------------------
# Selección, reentrenamiento y pronóstico de un origen
# ---------------------------------------------------------------------------

def _entrenar_ensamble(config, entrenamiento, escalador, n_sectores, validacion=None, epocas=None):
    redes, mejores = [], []
    for k, semilla in enumerate(SEMILLAS):
        red, epoca = modelos.entrenar(
            config, entrenamiento, escalador, n_sectores, HORIZONTE, semilla,
            validacion=validacion, epocas=None if epocas is None else epocas[k],
        )
        redes.append(red)
        mejores.append(epoca)
    return redes, mejores


def seleccionar(panel, origen, configuraciones=CONFIGURACIONES, log=print):
    """Validación interna: entrena con objetivos <= O-4 y valida en O-3..O."""
    n_sectores = len(panel.sectores)
    candidatos = []
    for config in configuraciones:
        inicio = time.perf_counter()
        entrenamiento, validacion = ventanas.particion_interna(panel, origen, config.ventana, HORIZONTE)
        escalador = EscaladorRobusto().ajustar(entrenamiento)
        redes, epocas = _entrenar_ensamble(config, entrenamiento, escalador, n_sectores, validacion)
        prediccion = modelos.predecir(redes, validacion, escalador, n_sectores)
        valor = modelos.puntaje(prediccion, validacion.objetivos)
        candidatos.append({
            "config": config, "puntaje_validacion": valor, "epocas": epocas,
            "n_entrenamiento": len(entrenamiento), "n_validacion": len(validacion),
            "bandas": calcular_bandas(prediccion, validacion.objetivos, HORIZONTE),
        })
        log(f"  {datos.etiqueta(origen)} {config.nombre}: validación={valor:.4f} "
            f"épocas={epocas} ({time.perf_counter() - inicio:.1f} s)")
    return candidatos


def reentrenar(panel, origen, candidato):
    """Reentrena con todo <= O, con la configuración y las épocas elegidas."""
    config = candidato["config"]
    entrenamiento = ventanas.ventanas_entrenamiento(panel, origen, config.ventana, HORIZONTE)
    escalador = EscaladorRobusto().ajustar(entrenamiento)
    redes, _ = _entrenar_ensamble(
        config, entrenamiento, escalador, len(panel.sectores), epocas=candidato["epocas"],
    )
    return redes, escalador, len(entrenamiento)


def pronosticar(panel, origen, config, redes, escalador, filas):
    pronostico = ventanas.ventanas_pronostico(panel, origen, config.ventana, HORIZONTE)
    prediccion = modelos.predecir(redes, pronostico, escalador, len(panel.sectores))
    por_fila = {int(e): prediccion[k] for k, e in enumerate(pronostico.empresa)}
    return {e: por_fila[e] for e in filas if e in por_fila}


def predicciones_referencias(panel, origen, filas):
    pos = panel.posicion(origen)
    salida = {nombre: {} for nombre in referencias.REFERENCIAS}
    for e in filas:
        ultimas = panel.variaciones[e, pos - 3:pos + 1, :]
        for nombre, funcion in referencias.REFERENCIAS.items():
            salida[nombre][e] = funcion(ultimas, HORIZONTE)
    return salida


def evaluar_origen(panel, origen, log=print, configuraciones=CONFIGURACIONES, variante_sin_calendario=False):
    """`variante_sin_calendario` (red v2): después de la búsqueda, prueba la
    mejor configuración sin el trimestre calendario en los extras y se queda
    con la de menor puntaje de validación interna."""
    candidatos = seleccionar(panel, origen, configuraciones=configuraciones, log=log)
    if variante_sin_calendario:
        mejor = min(candidatos, key=lambda c: c["puntaje_validacion"])
        candidatos += seleccionar(panel, origen, configuraciones=[replace(mejor["config"], calendario=False)], log=log)
    elegido = min(candidatos, key=lambda c: c["puntaje_validacion"])
    por_familia = {
        tipo: min((c for c in candidatos if c["config"].tipo == tipo), key=lambda c: c["puntaje_validacion"])
        for tipo in ("mlp", "gru")
    }
    filas = empresas_evaluables(panel, origen, VENTANA_MAXIMA)
    predicciones, entrenados = {}, {}
    for tipo, candidato in por_familia.items():
        redes, escalador, n_final = reentrenar(panel, origen, candidato)
        entrenados[tipo] = {"redes": redes, "escalador": escalador, "n_entrenamiento": n_final}
        predicciones[tipo] = pronosticar(panel, origen, candidato["config"], redes, escalador, filas)
    tipo_elegido = elegido["config"].tipo
    predicciones = {"red": predicciones[tipo_elegido], **predicciones}
    predicciones.update(predicciones_referencias(panel, origen, filas))

    resultado = calcular_metricas_origen(panel, origen, predicciones, HORIZONTE, bandas=elegido["bandas"])
    return {
        "origen": origen,
        "candidatos": candidatos,
        "elegido": elegido,
        "por_familia": por_familia,
        "entrenado_elegido": entrenados[tipo_elegido],
        "n_entrenamiento_final": {t: entrenados[t]["n_entrenamiento"] for t in entrenados},
        "filas_evaluadas": filas,
        "predicciones": predicciones,
        "metricas": resultado,
        "mae_h1": {m: mae_h1_promedio(resultado, m) for m in predicciones},
    }


def veredicto(resultados):
    mae_h1 = {datos.etiqueta(r["origen"]): r["mae_h1"] for r in resultados}
    return metricas.veredicto(mae_h1, ORIGEN_PRINCIPAL, list(ORIGENES_ROBUSTEZ))
