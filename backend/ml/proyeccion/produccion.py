"""Receta de producción de la red de proyección (modelo final v1, `mlp_v6_o64`).

Decisión del 6/12/2026 (HANDOFF, sección 1.10): el modelo final es la v1, un
MLP con ventana de 6 trimestres y 64 neuronas que promedia 3 semillas, con los
rezagos de las 3 variaciones logarítmicas (activo, pasivo, patrimonio), el
trimestre del año (one-hot) y el sector (one-hot); pronóstico directo h=1..4.
Horizonte máximo: 4 trimestres. No se repite la búsqueda de 8 configuraciones:
la configuración es fija.

Receta para un origen O (último trimestre con datos validados):
1. Validación interna (entrenamiento con objetivos <= O-4, validación O-3..O)
   solo para fijar las épocas de cada semilla con early stopping
   (evaluacion.seleccionar con una sola configuración).
2. Reentrenamiento con todas las ventanas <= O y esas épocas
   (evaluacion.reentrenar). Determinista: mismas semillas que el experimento.
3. Bandas conformal rolling por horizonte y variable, objetivo 80 %
   (conformal.py), con residuos de backtests de la MISMA receta en orígenes
   C <= O-4 (ver `origenes_calibracion_produccion`).
4. Proyección de cada empresa desde su propio último trimestre, si sigue
   publicando (ver `planificar_proyecciones`).

Este módulo no importa torch al cargarse: las funciones de armado, validación
y decisión funcionan sin él. Solo el entrenamiento y la inferencia con pesos
lo importan (y avisan con un error claro si falta requirements/ml.txt).
"""
import csv
import io
import math
import platform
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from . import conformal, datos, metricas, referencias

RECETA = "mlp_v6_o64"
CONFIG_RECETA = {"tipo": "mlp", "ventana": 6, "oculto": 64}
VENTANA = CONFIG_RECETA["ventana"]
HORIZONTE = 4
PRIMER_ORIGEN_CALIBRACION = "2018-T4"
HISTORIA_TRIMESTRES = 12
MODELOS_VALIDACION = ("red", "naive", "naive_estacional")
MENSAJE_DEPENDENCIAS = "Faltan dependencias de ML ({error}). Instalar con: pip install -r requirements/ml.txt"

METODO_BANDAS = (
    "split conformal rolling por horizonte y variable, cobertura objetivo 80 %: residuos "
    "log(x_{C+h}/x_C) - suma predicha 1..h de backtests de la misma receta con origen C <= O-4 "
    "(cierres de año desde 2018-T4 y, si no es cierre de año, el propio O-4)"
)


class DependenciasMLFaltantes(RuntimeError):
    """torch (requirements/ml.txt) no está instalado."""


def _ml():
    """Importa lo que necesita torch, con un error claro si falta."""
    try:
        import torch  # noqa: F401

        from . import evaluacion, modelos, ventanas
        from .escalado import EscaladorRobusto
    except ImportError as error:
        raise DependenciasMLFaltantes(MENSAJE_DEPENDENCIAS.format(error=error)) from error
    return evaluacion, modelos, ventanas, EscaladorRobusto


def configuracion():
    _, modelos, _, _ = _ml()
    return modelos.Configuracion(**CONFIG_RECETA)


# ---------------------------------------------------------------------------
# JSON seguro (NaN e infinito -> None; tipos numpy -> Python)
# ---------------------------------------------------------------------------

def a_json(objeto):
    """Convierte a tipos JSON estándar. NaN e infinito quedan como None, porque
    PostgreSQL (jsonb) no acepta NaN ni Infinity."""
    if isinstance(objeto, dict):
        return {str(k): a_json(v) for k, v in objeto.items()}
    if isinstance(objeto, np.ndarray):
        return a_json(objeto.tolist())
    if isinstance(objeto, (list, tuple)):
        return [a_json(v) for v in objeto]
    if isinstance(objeto, (bool, np.bool_)):
        return bool(objeto)
    if isinstance(objeto, np.integer):
        return int(objeto)
    if isinstance(objeto, (float, np.floating)):
        valor = float(objeto)
        return valor if math.isfinite(valor) else None
    return objeto


def _finito(valor):
    return valor is not None and math.isfinite(float(valor))


def _media(valores):
    return float(np.mean(valores)) if len(valores) else None


# ---------------------------------------------------------------------------
# Orígenes de calibración de las bandas
# ---------------------------------------------------------------------------

def origenes_calibracion_produccion(origen):
    """Orígenes C de los backtests cuyos residuos calibran las bandas de O.

    Regla de conformal.py: solo C <= O-4 (su horizonte 4 termina a más tardar
    en O, así que todos sus reales se conocían en O). Se usan los cierres de
    año desde 2018-T4 (los mismos del experimento: 2018-T4..2024-T4 para
    O = 2026-T3) y, además, el propio O-4 cuando no es un cierre de año (para
    O = 2026-T3, el origen 2025-T3).

    Por qué se agrega O-4: es consistente con la regla C <= O-4 (no usa nada
    que no se conociera en O) y es el único origen cuyos residuos cubren el año
    más reciente (2025-T4..2026-T3). Sin él, el residuo más nuevo termina en
    2025-T4 y las bandas ignoran justamente el movimiento de 2026 que las dejó
    angostas en el backtest (cobertura de 63 % en 2026 contra 80 % objetivo).
    Diferencia con el experimento: allí se calibró solo con cierres de año; la
    cobertura medida (75,8 % global) corresponde a ese esquema. Las bandas
    calibradas solo con cierres de año se guardan también en las métricas para
    poder compararlas.
    """
    primero = datos.parsear_trimestre(PRIMER_ORIGEN_CALIBRACION)
    limite = origen - 4
    origenes = [c for c in range(primero, limite + 1) if datos.trimestre_de_indice(c)[1] == 4]
    if limite >= primero and limite not in origenes:
        origenes.append(limite)
    return origenes


# ---------------------------------------------------------------------------
# Qué empresas se proyectan y desde dónde
# ---------------------------------------------------------------------------

def _ultima_posicion(panel, e):
    presentes = np.flatnonzero(np.any(np.isfinite(panel.niveles[e]), axis=1))
    return int(presentes[-1]) if presentes.size else None


def planificar_proyecciones(panel, origen):
    """{empresa: {"origen": índice | None, "motivo": texto | None}}.

    Se proyecta una empresa desde su propio último trimestre con datos
    validados si:
    - no está excluida del universo (BIT, CJN);
    - sigue publicando: su último trimestre es >= O-1 y se evalúa en el
      trimestre siguiente (AGU y MSC no se evalúan desde 2026);
    - tiene la ventana completa: las 6 variaciones de las 3 variables que
      terminan en ese trimestre existen (sin huecos ni niveles <= 0).
    """
    plan = {}
    for e, empresa in enumerate(panel.empresas):
        if empresa in datos.EXCLUIDAS:
            plan[empresa] = {"origen": None, "motivo": "Excluida del universo del modelo (titularizadora o cooperativa)."}
            continue
        pos = _ultima_posicion(panel, e)
        if pos is None:
            plan[empresa] = {"origen": None, "motivo": "Sin datos validados."}
            continue
        ultimo = panel.indice_inicial + pos
        if ultimo < origen - 1 or not datos.es_evaluable(empresa, ultimo + 1):
            plan[empresa] = {
                "origen": None,
                "motivo": f"Dejó de publicar: último trimestre validado {datos.etiqueta(ultimo)}.",
            }
            continue
        rezagos = panel.variaciones[e, max(pos - VENTANA + 1, 0):pos + 1, :]
        if pos - VENTANA + 1 < 0 or not np.all(np.isfinite(rezagos)):
            plan[empresa] = {
                "origen": None,
                "motivo": (
                    f"Ventana incompleta: faltan datos validados (o hay valores no positivos) en los "
                    f"{VENTANA} trimestres que terminan en {datos.etiqueta(ultimo)}."
                ),
            }
            continue
        plan[empresa] = {"origen": ultimo, "motivo": None}
    return plan


def _nivel_bs(valor):
    return 1000 * float(valor) if np.isfinite(valor) else None


def _historia(panel, e, pos):
    historia = []
    for p in range(max(pos - HISTORIA_TRIMESTRES + 1, 0), pos + 1):
        fila = {"trimestre": datos.etiqueta(panel.indice_inicial + p)}
        for k, variable in enumerate(datos.VARIABLES):
            fila[variable] = _nivel_bs(panel.niveles[e, p, k])
        historia.append(fila)
    return historia


def _proyeccion_empresa(panel, e, origen, prediccion, bandas):
    """Niveles en Bs (la BD guarda miles de Bs: x1000, como pipeline._filas_predicciones)."""
    pos = panel.posicion(origen)
    acumulado = np.cumsum(prediccion, axis=0)
    salida = []
    for h in range(1, HORIZONTE + 1):
        paso = {"h": h, "trimestre": datos.etiqueta(origen + h)}
        for k, variable in enumerate(datos.VARIABLES):
            nivel = 1000 * panel.niveles[e, pos, k] * float(np.exp(acumulado[h - 1, k]))
            inferior, superior = bandas[str(h)][variable]["acumulado"]
            variacion = float(prediccion[h - 1, k])
            paso[variable] = {
                "variacion_log": variacion,
                "variacion_pct": 100 * (math.exp(variacion) - 1),
                "variacion_acumulada_pct": 100 * (float(np.exp(acumulado[h - 1, k])) - 1),
                "nivel_bs": nivel,
                "banda_inferior_bs": nivel * float(np.exp(inferior)),
                "banda_superior_bs": nivel * float(np.exp(superior)),
            }
        salida.append(paso)
    return salida


def armar_proyecciones(panel, plan, predicciones, bandas, origen):
    """`predicciones`: {empresa: (H, 3) variaciones predichas desde su origen}.
    Devuelve, por empresa, historia real (últimos 12 trimestres, Bs) y
    proyección h=1..4 con bandas, o el motivo por el que no se proyecta."""
    empresas = {}
    for e, empresa in enumerate(panel.empresas):
        entrada = plan[empresa]
        pos = _ultima_posicion(panel, e)
        proyeccion, motivo = None, entrada["motivo"]
        if entrada["origen"] is not None:
            if empresa in predicciones:
                proyeccion = _proyeccion_empresa(panel, e, entrada["origen"], np.asarray(predicciones[empresa]), bandas)
            else:
                motivo = "El modelo no produjo pronóstico para esta empresa."
        empresas[empresa] = {
            "sector": panel.sector_de_empresa[e],
            "ultimo_trimestre": None if pos is None else datos.etiqueta(panel.indice_inicial + pos),
            "historia": [] if pos is None else _historia(panel, e, pos),
            "proyeccion": proyeccion,
            "motivo": motivo,
        }
    return {"origen": datos.etiqueta(origen), "horizonte": HORIZONTE, "unidad": "Bs", "empresas": empresas}


# ---------------------------------------------------------------------------
# Panel de validación: predicho vs. real
# ---------------------------------------------------------------------------

def _float(texto):
    return float(texto) if texto not in ("", None) else float("nan")


def filas_validacion_desde_backtest(panel, origen, prediccion_red):
    """Filas (empresa, variable, h) del backtest de la red desde `origen`,
    con las referencias naive y naive estacional sobre los mismos pares."""
    pos = panel.posicion(origen)
    n_trimestres = panel.niveles.shape[1]
    filas = []
    for e, pred in sorted(prediccion_red.items()):
        empresa = panel.empresas[e]
        ultimas = panel.variaciones[e, pos - 3:pos + 1, :]
        variaciones = {
            "red": np.asarray(pred, float),
            "naive": referencias.naive(ultimas, HORIZONTE),
            "naive_estacional": referencias.naive_estacional(ultimas, HORIZONTE),
        }
        for k, variable in enumerate(datos.VARIABLES):
            base = panel.niveles[e, pos, k]
            if not np.isfinite(base):
                continue
            niveles = {m: referencias.niveles_desde_variaciones(base, v[:, k]) for m, v in variaciones.items()}
            for h in range(1, HORIZONTE + 1):
                if not datos.es_evaluable(empresa, origen + h):
                    continue
                p = pos + h
                filas.append({
                    "empresa": empresa, "sector": panel.sector_de_empresa[e], "variable": variable, "h": h,
                    "trimestre": datos.etiqueta(origen + h),
                    "nivel_origen_bs": 1000 * float(base),
                    "variacion": {m: float(v[h - 1, k]) for m, v in variaciones.items()},
                    "nivel_bs": {m: 1000 * float(n[h - 1]) for m, n in niveles.items()},
                    "variacion_real": float(panel.variaciones[e, p, k]) if p < n_trimestres else float("nan"),
                    "real_bs": 1000 * float(panel.niveles[e, p, k]) if p < n_trimestres else float("nan"),
                })
    return filas


def filas_validacion_desde_csv(ruta, origen_etiqueta):
    """Filas del backtesting guardado (predicciones_backtesting.csv de
    pipeline.py) para un origen, con la red y las referencias naive."""
    agrupadas = {}
    with open(ruta, newline="", encoding="utf-8") as archivo:
        for registro in csv.DictReader(archivo):
            if registro["origen"] != origen_etiqueta or registro["modelo"] not in MODELOS_VALIDACION:
                continue
            clave = (registro["empresa"], registro["variable"], int(registro["h"]))
            fila = agrupadas.setdefault(clave, {
                "empresa": registro["empresa"], "sector": registro["sector"], "variable": registro["variable"],
                "h": int(registro["h"]), "trimestre": registro["trimestre"],
                "nivel_origen_bs": _float(registro["nivel_origen_bs"]),
                "variacion": {}, "nivel_bs": {},
                "variacion_real": _float(registro["variacion_real"]),
                "real_bs": _float(registro["nivel_real_bs"]),
            })
            fila["variacion"][registro["modelo"]] = _float(registro["variacion_predicha"])
            fila["nivel_bs"][registro["modelo"]] = _float(registro["nivel_predicho_bs"])
    orden = {v: k for k, v in enumerate(datos.VARIABLES)}
    completas = [f for f in agrupadas.values() if set(f["variacion"]) == set(MODELOS_VALIDACION)]
    return sorted(completas, key=lambda f: (f["empresa"], orden[f["variable"]], f["h"]))


def armar_validacion(filas, origen_etiqueta, bandas, fuente):
    """Panel predicho vs. real por empresa y métricas agregadas.

    - MAE de la variación logarítmica por h y variable para la red, naive y
      naive estacional, sobre los pares con variación real (los mismos para
      los 3 modelos), y su promedio sobre las celdas con datos.
    - Cobertura de la banda: proporción de niveles reales dentro de
      [x̂·e^lo, x̂·e^hi], solo donde el real está publicado.
    """
    origen = datos.parsear_trimestre(origen_etiqueta)
    trimestres = [datos.etiqueta(origen + h) for h in range(1, HORIZONTE + 1)]
    errores = {m: {h: {v: [] for v in datos.VARIABLES} for h in range(1, HORIZONTE + 1)} for m in MODELOS_VALIDACION}
    aciertos = {h: [] for h in range(1, HORIZONTE + 1)}
    con_real = set()
    empresas = {}
    for fila in filas:
        h, variable = fila["h"], fila["variable"]
        predicho, real = fila["nivel_bs"]["red"], fila["real_bs"]
        inferior, superior = bandas[str(h)][variable]["acumulado"]
        banda_inferior = predicho * float(np.exp(inferior)) if inferior is not None else None
        banda_superior = predicho * float(np.exp(superior)) if superior is not None else None
        hay_real = _finito(real)
        dentro = None
        if hay_real:
            con_real.add(fila["trimestre"])
            dentro = bool(
                (banda_inferior is None or real >= banda_inferior)
                and (banda_superior is None or real <= banda_superior)
            )
            if real > 0 and fila["nivel_origen_bs"] > 0:
                aciertos[h].append(dentro)
        if _finito(fila["variacion_real"]):
            for m in MODELOS_VALIDACION:
                errores[m][h][variable].append(abs(fila["variacion_real"] - fila["variacion"][m]))
        entrada = empresas.setdefault(fila["empresa"], {
            "sector": fila["sector"], "series": {v: [] for v in datos.VARIABLES},
        })
        entrada["series"][variable].append({
            "h": h,
            "trimestre": fila["trimestre"],
            "predicho_bs": predicho,
            "real_bs": real if hay_real else None,
            "error_abs_bs": abs(predicho - real) if hay_real else None,
            "error_pct": 100 * abs(predicho - real) / abs(real) if hay_real and real != 0 else None,
            "banda_inferior_bs": banda_inferior,
            "banda_superior_bs": banda_superior,
            "dentro_banda": dentro,
            "variacion_predicha": fila["variacion"]["red"],
            "variacion_real": fila["variacion_real"],
            "naive_bs": fila["nivel_bs"]["naive"],
            "naive_estacional_bs": fila["nivel_bs"]["naive_estacional"],
        })
    for entrada in empresas.values():
        for serie in entrada["series"].values():
            serie.sort(key=lambda x: x["h"])

    mae_variacion = {
        m: {str(h): {v: _media(errores[m][h][v]) for v in datos.VARIABLES} for h in errores[m]}
        for m in MODELOS_VALIDACION
    }
    promedio = {}
    for m in MODELOS_VALIDACION:
        celdas = [x for por_h in mae_variacion[m].values() for x in por_h.values() if x is not None]
        promedio[m] = _media(celdas)
    todos = [a for lista in aciertos.values() for a in lista]
    sin_real = [t for t in trimestres if t not in con_real]
    return a_json({
        "origen": origen_etiqueta,
        "fuente": fuente,
        "trimestres": trimestres,
        "trimestres_sin_real": sin_real,
        "nota": (f"Sin datos reales publicados para {', '.join(sin_real)}: esos trimestres no entran en "
                 f"las métricas." if sin_real else ""),
        "metricas": {
            "mae_variacion": mae_variacion,
            "mae_variacion_promedio": promedio,
            "n_pares": {str(h): {v: len(errores["red"][h][v]) for v in datos.VARIABLES} for h in errores["red"]},
            "cobertura_banda": {
                "objetivo": conformal.COBERTURA,
                "global": {"cobertura": _media(todos), "n": len(todos)},
                "por_horizonte": {str(h): {"cobertura": _media(a), "n": len(a)} for h, a in aciertos.items()},
            },
        },
        "empresas": empresas,
    })


def validacion_experimento_v1(dir_v1, ruta_metricas_v2, origen_etiqueta="2025-T4"):
    """Panel de validación 2026 con los resultados GUARDADOS del experimento 1
    (modelo v1 entrenado con datos <= 2025-T4): predicciones de
    ml_models/proyeccion/v1/predicciones_backtesting.csv y bandas conformal de
    la v1 para 2025-T4 guardadas por el experimento 2 en
    ml_models/proyeccion/v2/metricas.json (clave conformal.v1.bandas)."""
    import json

    guardado = json.loads(Path(ruta_metricas_v2).read_text(encoding="utf-8"))
    bandas = guardado["conformal"]["v1"]["bandas"][origen_etiqueta]
    filas = filas_validacion_desde_csv(Path(dir_v1) / "predicciones_backtesting.csv", origen_etiqueta)
    fuente = (
        f"Experimento 1: modelo v1 ({RECETA}) entrenado con datos <= {origen_etiqueta} "
        "(ml_models/proyeccion/v1/predicciones_backtesting.csv); bandas conformal de la v1 para "
        f"{origen_etiqueta} (ml_models/proyeccion/v2/metricas.json, conformal.v1)."
    )
    return armar_validacion(filas, origen_etiqueta, bandas, fuente)


# ---------------------------------------------------------------------------
# Campeona / retadora
# ---------------------------------------------------------------------------

def puntajes_ventana(panel, origen, predicciones):
    """MAE de la variación logarítmica promediado sobre h=1..4 y las 3
    variables (celdas h x variable, metricas.mae_criterio2) en la ventana
    O+1..O+4, con los mismos pares para todos los modelos (empresas con
    pronóstico de todos; evaluacion.pares_variacion). Agrega la naive."""
    evaluacion = _ml()[0]
    filas = set.intersection(*[set(p) for p in predicciones.values()]) if predicciones else set()
    completas = {m: {e: p[e] for e in filas} for m, p in predicciones.items()}
    completas["naive"] = {e: np.zeros((HORIZONTE, len(datos.VARIABLES))) for e in filas}
    pares = evaluacion.pares_variacion(panel, origen, completas, HORIZONTE)
    horizontes = tuple(range(1, HORIZONTE + 1))
    return {
        "origen": datos.etiqueta(origen),
        "ventana": [datos.etiqueta(origen + h) for h in horizontes],
        "puntajes": {m: metricas.mae_criterio2(pares, m, horizontes) for m in completas},
        "n_pares": int(len(pares["real"])),
        "n_empresas": int(len(set(pares["empresa"].tolist()))),
    }


def decidir(puntaje_retadora, puntaje_campeona):
    """Regla de activación: la retadora se activa solo si su MAE en la ventana
    de evaluación es <= el de la campeona. Sin campeona, se activa; sin pares
    evaluables, se rechaza (no hay evidencia)."""
    if not _finito(puntaje_retadora):
        return False, "Rechazada: la retadora no tiene pares evaluables en la ventana; no hay evidencia para activarla."
    if not _finito(puntaje_campeona):
        return True, f"Activada: no había versión activa con la cual comparar (MAE retadora {puntaje_retadora:.5f})."
    if puntaje_retadora <= puntaje_campeona:
        return True, f"Activada: MAE retadora {puntaje_retadora:.5f} <= MAE campeona {puntaje_campeona:.5f}."
    return False, f"Rechazada: MAE retadora {puntaje_retadora:.5f} > MAE campeona {puntaje_campeona:.5f}."


def evaluar_campeon_retador(resultado, campeona):
    """Protocolo campeona/retadora (C_new = corte de los datos validados actuales):

    - Ventana de evaluación W = C_new-3..C_new, pronóstico desde C_new-4.
    - Puntaje de la retadora: la misma receta entrenada solo con datos
      <= C_new-4 (nunca ve W). Es el backtest de calibración de ese origen.
    - Puntaje de la campeona: inferencia con los pesos guardados de la versión
      activa desde C_new-4, sobre el mismo conjunto de empresas. Puede haber
      visto W al entrenar, lo que la favorece: la comparación es conservadora.
    - La naive se informa sobre los mismos pares, solo como referencia.
    Métrica: MAE de la variación logarítmica promediado sobre h=1..4 y las 3
    variables. `campeona`: {"pesos", "escalador"} o None.
    """
    panel = resultado["panel"]
    origen = resultado["origen_reciente"]
    predicciones = {"retadora": resultado["backtests"][origen]["prediccion"]}
    if campeona is not None:
        predicciones["campeona"] = predecir_con_pesos(
            campeona["pesos"], campeona["escalador"], panel, origen, list(predicciones["retadora"]),
        )
    puntajes = puntajes_ventana(panel, origen, predicciones)
    return a_json({
        "origen": puntajes["origen"],
        "ventana": puntajes["ventana"],
        "puntaje_retadora": puntajes["puntajes"]["retadora"],
        "puntaje_campeona": puntajes["puntajes"].get("campeona"),
        "puntaje_naive": puntajes["puntajes"]["naive"],
        "n_pares": puntajes["n_pares"],
        "n_empresas": puntajes["n_empresas"],
    })


# ---------------------------------------------------------------------------
# Pesos en bytes (se guardan en la BD) e inferencia con ellos
# ---------------------------------------------------------------------------

def serializar_pesos(redes, config, sectores):
    import torch

    buffer = io.BytesIO()
    torch.save(
        {
            "config": config.a_dict(), "horizonte": HORIZONTE,
            "sectores": list(sectores), "n_sectores": len(sectores),
            "estados": [red.state_dict() for red in redes],
        },
        buffer,
    )
    return buffer.getvalue()


def cargar_redes(pesos):
    import torch

    _, modelos, _, _ = _ml()
    contenido = torch.load(io.BytesIO(bytes(pesos)), weights_only=True)
    config = modelos.Configuracion(**contenido["config"])
    redes = []
    for estado in contenido["estados"]:
        red = modelos.construir_red(config, contenido["n_sectores"], contenido["horizonte"])
        red.load_state_dict(estado)
        redes.append(red)
    return redes, config, list(contenido["sectores"]), contenido["horizonte"]


def predecir_con_pesos(pesos, escalador_dict, panel, origen, filas):
    """Pronóstico del ensamble guardado desde `origen` para las filas del panel
    pedidas: {fila: (H, 3)}. El one-hot de sector usa la lista de sectores de
    la versión; una empresa de un sector que la versión no conoce se omite."""
    _, modelos, ventanas, EscaladorRobusto = _ml()
    redes, config, sectores, horizonte = cargar_redes(pesos)
    pronostico = ventanas.ventanas_pronostico(panel, origen, config.ventana, horizonte)
    pedidas = set(int(f) for f in filas)
    nombres = [panel.sectores[s] for s in pronostico.sector]
    mascara = np.array(
        [int(e) in pedidas and n in sectores for e, n in zip(pronostico.empresa, nombres)], dtype=bool,
    )
    if not mascara.any():
        return {}
    pronostico = pronostico.subconjunto(mascara)
    pronostico.sector = np.array([sectores.index(panel.sectores[s]) for s in pronostico.sector], dtype=int)
    escalador = EscaladorRobusto.desde_dict(escalador_dict)
    prediccion = modelos.predecir(redes, pronostico, escalador, len(sectores))
    return {int(e): prediccion[k] for k, e in enumerate(pronostico.empresa)}


# ---------------------------------------------------------------------------
# Entrenamiento
# ---------------------------------------------------------------------------

def entrenar_receta(panel, origen, log=print):
    """Pasos 1 y 2 de la receta: épocas por semilla con la validación interna
    (O-3..O) y reentrenamiento con todas las ventanas <= O."""
    evaluacion, _, _, _ = _ml()
    config = configuracion()
    candidato = evaluacion.seleccionar(panel, origen, configuraciones=[config], log=log)[0]
    redes, escalador, n_entrenamiento = evaluacion.reentrenar(panel, origen, candidato)
    return {
        "config": config, "redes": redes, "escalador": escalador, "epocas": candidato["epocas"],
        "puntaje_validacion": candidato["puntaje_validacion"], "n_entrenamiento": n_entrenamiento,
    }


def backtest_receta(panel, origen, log=print):
    """La receta entrenada con datos <= origen y su pronóstico desde el origen
    para las empresas evaluables (ventana de 6 completa)."""
    evaluacion, _, _, _ = _ml()
    modelo = entrenar_receta(panel, origen, log)
    filas = evaluacion.empresas_evaluables(panel, origen, VENTANA)
    prediccion = evaluacion.pronosticar(panel, origen, modelo["config"], modelo["redes"], modelo["escalador"], filas)
    return {
        "origen": origen, "prediccion": prediccion, "epocas": modelo["epocas"],
        "puntaje_validacion": modelo["puntaje_validacion"], "n_entrenamiento": modelo["n_entrenamiento"],
    }


def _versiones():
    import pandas
    import torch

    return {
        "python": platform.python_version(), "torch": torch.__version__,
        "numpy": np.__version__, "pandas": pandas.__version__,
    }


def _config_json(modelo, panel, evaluacion):
    config = modelo["config"]
    return {
        "receta": RECETA,
        "modelo": config.a_dict(),
        "descripcion": "MLP: rezagos aplanados + extras -> 2 capas ocultas ReLU + dropout -> H*3",
        "entradas": {
            "rezagos": f"{config.ventana} x 3 variaciones logarítmicas (activo, pasivo, patrimonio)",
            "extras": "trimestre del año del primer trimestre pronosticado (one-hot 4) + sector (one-hot)",
        },
        "horizonte": HORIZONTE,
        "variables": list(datos.VARIABLES),
        "sectores": list(panel.sectores),
        "semillas": list(evaluacion.SEMILLAS),
        "epocas_por_semilla": modelo["epocas"],
        "escalado": "robusto por variable (mediana, IQR/1.349), ajustado solo con entrenamiento",
        "incertidumbre": METODO_BANDAS,
        "universo": {
            "excluidas": sorted(datos.EXCLUIDAS),
            "no_evaluadas_2026": sorted(datos.NO_EVALUADAS_2026),
            "empresas": list(panel.empresas),
        },
        "versiones": _versiones(),
    }


def entrenar_produccion(df_crudo, hash_snapshot, log=print, origenes_calibracion=None):
    """Corre la receta completa sobre un snapshot de reportes PROCESADOS.

    Devuelve {"version": datos para VersionModeloProyeccion, y lo necesario
    para la evaluación campeona/retadora (panel, backtests, origen_reciente)}.
    La validación de la versión es el backtest desde O-4 (ventana O-3..O,
    nunca vista por ese modelo), con bandas calibradas con orígenes <= O-8.
    """
    evaluacion, _, _, _ = _ml()
    inicio = time.perf_counter()
    df = datos.filtrar_universo(df_crudo)
    panel = datos.construir_panel(df)
    panel_completo = datos.construir_panel(df_crudo)
    origen = panel.indice_final
    origen_reciente = origen - 4
    calibracion = (origenes_calibracion_produccion(origen) if origenes_calibracion is None
                   else sorted(origenes_calibracion))
    log(f"Corte de datos: {datos.etiqueta(origen)}; calibración: {[datos.etiqueta(c) for c in calibracion]}.")

    backtests = {}
    for c in sorted(set(calibracion) | {origen_reciente}):
        inicio_origen = time.perf_counter()
        backtests[c] = backtest_receta(panel, c, log)
        log(f"Backtest {datos.etiqueta(c)}: {len(backtests[c]['prediccion'])} empresas "
            f"({time.perf_counter() - inicio_origen:.1f} s).")
    residuos = {
        c: conformal.residuos_acumulados(panel, c, backtests[c]["prediccion"], HORIZONTE) for c in calibracion
    }
    bandas = conformal.bandas_para_origen(origen, residuos, HORIZONTE)
    anuales = {c: r for c, r in residuos.items() if datos.trimestre_de_indice(c)[1] == 4}
    bandas_solo_anuales = conformal.bandas_para_origen(origen, anuales, HORIZONTE)

    modelo = entrenar_receta(panel, origen, log)
    plan = planificar_proyecciones(panel_completo, origen)
    predicciones = {}
    for origen_empresa in sorted({p["origen"] for p in plan.values() if p["origen"] is not None}):
        filas = [panel.fila(e) for e, p in plan.items() if p["origen"] == origen_empresa]
        pronostico = evaluacion.pronosticar(
            panel, origen_empresa, modelo["config"], modelo["redes"], modelo["escalador"], filas,
        )
        predicciones.update({panel.empresas[e]: valor for e, valor in pronostico.items()})
    proyecciones = armar_proyecciones(panel_completo, plan, predicciones, bandas, origen)

    reciente = backtests[origen_reciente]
    evaluacion_reciente = puntajes_ventana(panel, origen_reciente, {"retadora": reciente["prediccion"]})
    bandas_reciente = conformal.bandas_para_origen(origen_reciente, residuos, HORIZONTE)
    validacion = armar_validacion(
        filas_validacion_desde_backtest(panel, origen_reciente, reciente["prediccion"]),
        datos.etiqueta(origen_reciente), bandas_reciente,
        fuente=(f"Receta {RECETA} entrenada con datos <= {datos.etiqueta(origen_reciente)} (nunca vio "
                f"{evaluacion_reciente['ventana'][0]}..{evaluacion_reciente['ventana'][-1]}); bandas "
                f"calibradas con orígenes <= {datos.etiqueta(origen_reciente - 4)}."),
    )

    proyectadas = sorted(e for e, d in proyecciones["empresas"].items() if d["proyeccion"])
    sin_proyeccion = {e: d["motivo"] for e, d in proyecciones["empresas"].items() if not d["proyeccion"]}
    duracion = time.perf_counter() - inicio
    metricas_version = {
        "receta": RECETA,
        "origen_entrenamiento": datos.etiqueta(origen),
        "epocas_por_semilla": modelo["epocas"],
        "puntaje_validacion_interna": modelo["puntaje_validacion"],
        "n_ventanas_entrenamiento": modelo["n_entrenamiento"],
        "n_empresas_proyectadas": len(proyectadas),
        "empresas_proyectadas": proyectadas,
        "empresas_sin_proyeccion": sin_proyeccion,
        "calibracion": {
            "metodo": METODO_BANDAS,
            "cobertura_objetivo": conformal.COBERTURA,
            "origenes": [datos.etiqueta(c) for c in calibracion],
            "residuos_por_origen": {
                datos.etiqueta(c): int(sum(len(x) for x in celdas.values())) for c, celdas in sorted(residuos.items())
            },
            "backtests": {
                datos.etiqueta(c): {
                    "epocas_por_semilla": b["epocas"], "puntaje_validacion_interna": b["puntaje_validacion"],
                    "n_empresas": len(b["prediccion"]),
                }
                for c, b in sorted(backtests.items())
            },
            "bandas_solo_cierres_anuales": bandas_solo_anuales,
        },
        "evaluacion_ventana_reciente": evaluacion_reciente,
        "cobertura_ventana_reciente": validacion["metricas"]["cobertura_banda"],
        "duracion_segundos": round(duracion, 1),
    }
    version = {
        "receta": RECETA,
        "fecha_entrenamiento": datetime.now(timezone.utc),
        "datos_hasta": datos.etiqueta(origen),
        "snapshot_sha256": hash_snapshot,
        "metricas": a_json(metricas_version),
        "pesos": serializar_pesos(modelo["redes"], modelo["config"], panel.sectores),
        "escalador": a_json(modelo["escalador"].a_dict()),
        "config": a_json(_config_json(modelo, panel, evaluacion)),
        "bandas": a_json(bandas),
        "proyecciones": a_json(proyecciones),
        "validacion": validacion,
    }
    log(f"Proyectadas {len(proyectadas)} empresas; sin proyección {len(sin_proyeccion)}. "
        f"Duración {duracion / 60:.1f} min.")
    return {
        "origen": origen, "origen_reciente": origen_reciente, "panel": panel,
        "backtests": backtests, "residuos": residuos, "version": version,
    }
