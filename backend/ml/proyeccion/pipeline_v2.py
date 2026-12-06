"""Experimento 2 completo, con un solo comando.

1. Snapshot v2 (totales + cuentas mapeadas) y snapshot del experimento 1.
2. Backtesting con el mismo protocolo del experimento 1 en los orígenes de
   prueba (2025-T4, 2022-T4, 2023-T4, 2024-T4) y en los de calibración
   (2018-T4..2021-T4), para la red v1 (control de reproducción) y la red v2
   (features nuevas, calculadas para cada origen solo con datos <= origen).
3. Criterio 1 (v2), criterio 2 con bootstrap (v2 oficial, v1 comparación),
   propios y sobre la intersección de pares.
4. Bandas conformal rolling (conformal.py) para v1 y v2 y su cobertura.
5. Modelo v2 versionado, métricas, predicciones, gráficos e informe.
"""
import csv
import json
import time
from datetime import datetime
from pathlib import Path

import numpy as np

from . import caracteristicas, conformal, criterio2, cuentas, datos, evaluacion, informe, informe_v2, metricas
from .pipeline import _escribir_json, _filas_predicciones, _limpiar, _metricas_origen_json, _versiones

ORIGENES_PRUEBA = (evaluacion.ORIGEN_PRINCIPAL, *evaluacion.ORIGENES_ROBUSTEZ)
# Orígenes extra solo para calibrar las bandas conformal: el primero de
# prueba (2022-T4) se calibra con cierres de año <= 2021-T4. Empiezan en
# 2018-T4 para que la validación interna (objetivos <= O-4) tenga historia.
ORIGENES_CALIBRACION = ("2018-T4", "2019-T4", "2020-T4", "2021-T4")
MODELOS_CRITERIO = criterio2.MODELOS
EMPRESAS_GRAFICOS = ("DIN", "IEL", "TCB", "TDE")
UMBRAL_SALTO = 0.05  # 5 puntos porcentuales del activo


# ---------------------------------------------------------------------------
# Datos, cierres y verificación del mapeo entre esquemas
# ---------------------------------------------------------------------------

def resumir_datos_v2(df_crudo, df, ruta_snapshot, hash_snapshot):
    cobertura = {
        campo: {"sin_dato": int(df[campo].isna().sum()), "ceros": int((df[campo] == 0).sum())}
        for campo in cuentas.CAMPOS_CUENTAS
    }
    incompletos = df[df["cuentas_completas"] == 0]
    return {
        "ruta_snapshot": str(ruta_snapshot).replace("\\", "/"),
        "hash": hash_snapshot,
        "reportes_snapshot": len(df_crudo),
        "reportes_universo": len(df),
        "n_empresas": int(df["empresa"].nunique()),
        "reportes_por_esquema": {str(k): int(v) for k, v in df["esquema"].value_counts().sort_index().items()},
        "reportes_con_cuentas_completas": int(df["cuentas_completas"].sum()),
        "reportes_incompletos": [
            f"{e} {g}-T{t} (esquema {s})"
            for e, g, t, s in zip(incompletos["empresa"], incompletos["gestion"],
                                  incompletos["trimestre"], incompletos["esquema"])
        ],
        "cobertura_cuentas": cobertura,
        "equivalencias": cuentas.EQUIVALENCIAS,
        "canales_usados": list(caracteristicas.CANALES),
    }


def tabla_cierres(panel):
    filas = []
    for e, empresa in enumerate(panel.empresas):
        cierre = panel.cierres[e]
        filas.append({
            "empresa": empresa,
            "sector": panel.sector_de_empresa[e],
            "trimestre_reinicio": cierre.trimestre_reinicio,
            "mes_cierre": cierre.mes_cierre,
            "n_votos": cierre.n_votos,
            "apoyo": cierre.apoyo,
            "confiable": cierre.confiable,
            "votos": {str(g): q for g, q in sorted(cierre.votos.items())},
        })
    return filas


def _estadisticos_cambio(cambios):
    cambios = np.asarray(cambios, float)
    cambios = cambios[np.isfinite(cambios)]
    if not cambios.size:
        return {"n": 0, "mediana": None, "p90": None, "proporcion_mayor_5pp": None}
    return {
        "n": int(cambios.size),
        "mediana": float(np.median(cambios)),
        "p90": float(np.percentile(cambios, 90)),
        "proporcion_mayor_5pp": float(np.mean(cambios > UMBRAL_SALTO)),
    }


def verificacion_esquemas(df):
    """Cambio absoluto de deuda bancaria (CP+LP)/activo y disponibilidades/activo
    entre trimestres consecutivos T4 -> T1: en el paso de 5 a 7 dígitos
    (2023-T4 -> 2024-T1) frente a los demás años. Si el mapeo es robusto, la
    transición no debe saltar más que un T4 -> T1 cualquiera."""
    d = df.copy()
    d["indice"] = d["gestion"] * 4 + d["trimestre"] - 1
    d = d.sort_values(["empresa", "indice"]).reset_index(drop=True)
    cocientes = {
        "deuda_bancaria": (d["deudas_bancarias_cp"] + d["deudas_bancarias_lp"]) / d["activo"],
        "disponibilidades": d["disponibilidades"] / d["activo"],
    }
    consecutivo = d.groupby("empresa")["indice"].diff() == 1
    es_t1 = d["trimestre"] == 1
    transicion = consecutivo & es_t1 & (d["gestion"] == 2024)
    otras = consecutivo & es_t1 & (d["gestion"] != 2024)
    resultado = {}
    for nombre, cociente in cocientes.items():
        cambio = cociente.groupby(d["empresa"]).diff().abs()
        resultado[nombre] = {
            "transicion_2024_t1": _estadisticos_cambio(cambio[transicion]),
            "otras_t4_t1": _estadisticos_cambio(cambio[otras]),
        }
    return resultado


# ---------------------------------------------------------------------------
# Backtesting de los dos experimentos
# ---------------------------------------------------------------------------

def _registrar(r, etiqueta, inicio, log, prefijo):
    r["segundos"] = time.perf_counter() - inicio
    log(f"[{prefijo}] {etiqueta}: elegido {r['elegido']['config'].nombre} ({r['segundos']:.0f} s); MAE h1: "
        + ", ".join(f"{m}={v:.4f}" for m, v in r["mae_h1"].items()))
    return r


def backtest_v1(panel, etiquetas, log=print):
    resultados = {}
    for etiqueta in etiquetas:
        inicio = time.perf_counter()
        r = evaluacion.evaluar_origen(panel, datos.parsear_trimestre(etiqueta), log=log)
        r["panel"] = panel
        resultados[etiqueta] = _registrar(r, etiqueta, inicio, log, "v1")
    return resultados


def backtest_v2(df, etiquetas, log=print):
    """El panel (cierres y canales) se arma para cada origen con datos <= origen."""
    resultados = {}
    for etiqueta in etiquetas:
        inicio = time.perf_counter()
        origen = datos.parsear_trimestre(etiqueta)
        panel = caracteristicas.construir_panel_v2(df, origen)
        r = evaluacion.evaluar_origen(panel, origen, log=log, variante_sin_calendario=True)
        r["panel"] = panel
        resultados[etiqueta] = _registrar(r, etiqueta, inicio, log, "v2")
    return resultados


def reproduccion_v1(resultados_v1, ruta_metricas_v1):
    """¿El experimento 1 corrido con el código actual da exactamente las
    métricas guardadas en ml_models/proyeccion/v1/metricas.json?"""
    guardado = json.loads(Path(ruta_metricas_v1).read_text(encoding="utf-8"))["origenes"]
    detalle = {}
    for etiqueta, previo in guardado.items():
        r = resultados_v1[etiqueta]
        propio = json.loads(json.dumps(_limpiar(r["metricas"])))
        detalle[etiqueta] = {
            "metricas_iguales": propio == previo["metricas"],
            "elegido_igual": r["elegido"]["config"].nombre == previo["elegido"],
        }
    return {
        "reproduce": all(d["metricas_iguales"] and d["elegido_igual"] for d in detalle.values()),
        "detalle": detalle,
    }


# ---------------------------------------------------------------------------
# Criterio 2 y comparación de experimentos
# ---------------------------------------------------------------------------

def pares_criterio(r):
    predicciones = {m: r["predicciones"][m] for m in MODELOS_CRITERIO}
    return evaluacion.pares_variacion(r["panel"], r["origen"], predicciones, evaluacion.HORIZONTE)


def _en_horizontes(pares, etiqueta):
    return criterio2.filtrar_pares(pares, {
        c for c in criterio2.claves(pares) if c[1] in metricas.horizontes_criterio2(etiqueta)
    })


def comparar_pares(pares_v1, pares_v2):
    resumen = {}
    for etiqueta in pares_v1:
        a, b = criterio2.claves(pares_v1[etiqueta]), criterio2.claves(pares_v2[etiqueta])
        empresas_a, empresas_b = {c[0] for c in a}, {c[0] for c in b}
        resumen[etiqueta] = {
            "n_v1": len(a), "n_v2": len(b), "n_comunes": len(a & b),
            "empresas_solo_v1": sorted(empresas_a - empresas_b),
            "empresas_solo_v2": sorted(empresas_b - empresas_a),
        }
    return resumen


def _interseccion(pares_v1, pares_v2):
    comunes = {e: criterio2.claves(pares_v1[e]) & criterio2.claves(pares_v2[e]) for e in pares_v1}
    return (
        {e: criterio2.filtrar_pares(pares_v1[e], comunes[e]) for e in pares_v1},
        {e: criterio2.filtrar_pares(pares_v2[e], comunes[e]) for e in pares_v2},
    )


def bootstrap_v2_contra_v1(pares_v1, pares_v2, replicas=metricas.REPLICAS_BOOTSTRAP,
                           semilla=metricas.SEMILLA_BOOTSTRAP):
    """Complementario (no es parte del criterio): MAE(v2) − MAE(v1) sobre los
    pares comunes de todos los orígenes, bootstrap pareado por empresa."""
    inter_v1, inter_v2 = _interseccion(pares_v1, pares_v2)
    empresas, errores_v1, errores_v2 = [], [], []
    for etiqueta in inter_v1:
        a, b = _en_horizontes(inter_v1[etiqueta], etiqueta), _en_horizontes(inter_v2[etiqueta], etiqueta)
        orden_a = np.lexsort((a["variable"], a["h"], a["empresa"].astype(str)))
        orden_b = np.lexsort((b["variable"], b["h"], b["empresa"].astype(str)))
        empresas.append(a["empresa"][orden_a])
        errores_v1.append(np.abs(a["real"] - a["pred"]["red"])[orden_a])
        errores_v2.append(np.abs(b["real"] - b["pred"]["red"])[orden_b])
    return metricas.bootstrap_pareado_por_empresa(
        np.concatenate(empresas), np.concatenate(errores_v2), np.concatenate(errores_v1),
        replicas=replicas, semilla=semilla,
    )


def _mae_h1(pares_por_origen):
    return {e: {m: metricas.mae_criterio2(p, m, (1,)) for m in MODELOS_CRITERIO} for e, p in pares_por_origen.items()}


def evaluar_criterios_2(resultados_v1, resultados_v2, log=print):
    principal, robustez = ORIGENES_PRUEBA[0], list(ORIGENES_PRUEBA[1:])
    pares_v1 = {e: pares_criterio(resultados_v1[e]) for e in ORIGENES_PRUEBA}
    pares_v2 = {e: pares_criterio(resultados_v2[e]) for e in ORIGENES_PRUEBA}
    inter_v1, inter_v2 = _interseccion(pares_v1, pares_v2)
    salida = {
        "documento": "docs/ml/criterio_aceptacion_v2.md",
        "propio": {
            "v2": criterio2.evaluar(pares_v2, principal, robustez),
            "v1": criterio2.evaluar(pares_v1, principal, robustez),
        },
        "interseccion": {
            "v2": criterio2.evaluar(inter_v2, principal, robustez),
            "v1": criterio2.evaluar(inter_v1, principal, robustez),
        },
        "mae_h1": {
            "propio": {"v2": _mae_h1(pares_v2), "v1": _mae_h1(pares_v1)},
            "interseccion": {"v2": _mae_h1(inter_v2), "v1": _mae_h1(inter_v1)},
        },
        "universo_pares": comparar_pares(pares_v1, pares_v2),
        "bootstrap_v2_menos_v1": bootstrap_v2_contra_v1(pares_v1, pares_v2),
    }
    v = salida["propio"]["v2"]["veredicto"]
    log(f"Criterio 2 (v2): {'CUMPLE' if v['cumple'] else 'NO CUMPLE'}; IC 95 % "
        f"[{v['bootstrap']['ic_inferior']:.5f}, {v['bootstrap']['ic_superior']:.5f}]")
    return salida


# ---------------------------------------------------------------------------
# Bandas conformal
# ---------------------------------------------------------------------------

def conformal_experimento(resultados):
    """Residuos de todos los orígenes (calibración y prueba) y, para cada
    origen de prueba, bandas calibradas con orígenes <= O-4 y aciertos de esas
    bandas y de las originales (validación interna) sobre los mismos pares."""
    horizonte = evaluacion.HORIZONTE
    residuos = {
        r["origen"]: conformal.residuos_acumulados(r["panel"], r["origen"], r["predicciones"]["red"], horizonte)
        for r in resultados.values()
    }
    bandas, aciertos_conformal, aciertos_original = {}, {}, {}
    for etiqueta in ORIGENES_PRUEBA:
        r = resultados[etiqueta]
        origen = r["origen"]
        bandas[etiqueta] = conformal.bandas_para_origen(origen, residuos, horizonte)
        prediccion = r["predicciones"]["red"]
        aciertos_conformal[origen] = conformal.aciertos_por_celda(
            r["panel"], origen, prediccion, bandas[etiqueta], horizonte)
        aciertos_original[origen] = conformal.aciertos_por_celda(
            r["panel"], origen, prediccion, r["elegido"]["bandas"], horizonte)
    return {
        "metodo": (
            "split conformal rolling por horizonte y variable, cobertura objetivo 80 %: residuos "
            "log(x_{C+h}/x_C) - suma predicha 1..h de los backtests con origen C <= O-4 (cierres de año "
            "desde 2018-T4); extremos = k-ésimos residuos con k_inf = floor((n+1)·0,1) y "
            "k_sup = ceil((n+1)·0,9)"
        ),
        "cobertura_objetivo": conformal.COBERTURA,
        "residuos_por_origen": {
            datos.etiqueta(o): {f"{h}|{v}": int(len(x)) for (h, v), x in celdas.items()}
            for o, celdas in sorted(residuos.items())
        },
        "bandas": bandas,
        "cobertura_conformal": conformal.resumir_cobertura(aciertos_conformal),
        "cobertura_original": conformal.resumir_cobertura(aciertos_original),
    }


# ---------------------------------------------------------------------------
# Artefactos
# ---------------------------------------------------------------------------

def _guardar_modelo_v2(dir_modelo, principal, resumen, versiones, bandas, duracion):
    import torch

    panel = principal["panel"]
    elegido = principal["elegido"]
    config = elegido["config"]
    entrenado = principal["entrenado_elegido"]
    dir_modelo = Path(dir_modelo)
    dir_modelo.mkdir(parents=True, exist_ok=True)
    torch.save(
        {
            "config": config.a_dict(), "horizonte": evaluacion.HORIZONTE,
            "n_sectores": len(panel.sectores),
            "canales": list(caracteristicas.CANALES),
            "n_estaticos": caracteristicas.N_ESTATICOS,
            "estados": [red.state_dict() for red in entrenado["redes"]],
        },
        dir_modelo / "pesos.pt",
    )
    _escribir_json(dir_modelo / "escalador.json", entrenado["escalador"].a_dict())
    config_json = {
        "version": "v2",
        "fecha_entrenamiento": datetime.now().isoformat(timespec="seconds"),
        "duracion_minutos": round(duracion / 60, 1),
        "origen_entrenamiento": evaluacion.ORIGEN_PRINCIPAL,
        "datos_hasta": evaluacion.ORIGEN_PRINCIPAL,
        "arquitectura": {
            "tipo": config.tipo,
            "descripcion": (
                "MLP: rezagos aplanados (variaciones + canales) + extras -> 2 capas ocultas ReLU + dropout -> H*3"
                if config.tipo == "mlp" else
                "GRU(1 capa) sobre rezagos (variaciones + canales); último estado + extras -> "
                "capa oculta ReLU + dropout -> H*3"
            ),
            "oculto": config.oculto,
            "entradas": {
                "rezagos": f"{config.ventana} x (3 variaciones logarítmicas + {len(caracteristicas.CANALES)} canales)",
                "canales": list(caracteristicas.CANALES),
                "extras": (
                    ("trimestre calendario de O+1 (one-hot 4) + " if config.calendario else "")
                    + "sector (one-hot) + posición fiscal de O+1 (one-hot 4) + inferencia_dudosa"
                ),
            },
            "salidas": f"{evaluacion.HORIZONTE} horizontes x 3 variables (pronóstico directo)",
        },
        "hiperparametros": {
            **config.a_dict(),
            "calendario": config.calendario,
            "tamano_lote": 128, "epocas_maximas": 300, "paciencia": 30,
            "perdida": "L1 enmascarada sobre objetivos escalados",
            "recorte_entrada": 5.0,
        },
        "ventana": config.ventana,
        "horizonte": evaluacion.HORIZONTE,
        "variables": list(datos.VARIABLES),
        "sectores": panel.sectores,
        "semillas": list(evaluacion.SEMILLAS),
        "epocas_por_semilla": elegido["epocas"],
        "puntaje_validacion_interna": elegido["puntaje_validacion"],
        "criterio_seleccion": (
            "mínimo MAE medio de la variación (celdas h x variable) en la validación interna O-3..O; "
            "8 configuraciones del experimento 1 + la mejor de ellas sin trimestre calendario"
        ),
        "n_ventanas_entrenamiento": entrenado["n_entrenamiento"],
        "escalado": "robusto por variable y por canal (mediana, IQR/1.349), ajustado solo con entrenamiento",
        "cierres_fiscales": tabla_cierres(panel),
        "regla_cierre": "confiable si hay >= 2 años con voto y el trimestre de reinicio más votado reúne >= 2/3",
        "incertidumbre": {
            "metodo": "split conformal con residuos de los backtests 2018-T4..2024-T4 (cobertura objetivo 80 %)",
            "bandas": bandas,
        },
        "snapshot": {"ruta": resumen["ruta_snapshot"], "sha256": resumen["hash"]},
        "universo": {
            "excluidas": sorted(datos.EXCLUIDAS),
            "no_evaluadas_2026": sorted(datos.NO_EVALUADAS_2026),
            "empresas": panel.empresas,
        },
        "versiones": versiones,
    }
    _escribir_json(dir_modelo / "config.json", config_json)
    return config_json


def _escribir_predicciones(ruta, resultados, bandas_conformal):
    with open(ruta, "w", newline="", encoding="utf-8") as archivo:
        escritor = None
        for etiqueta in ORIGENES_PRUEBA:
            r = resultados[etiqueta]
            bandas = bandas_conformal[etiqueta]
            for fila in _filas_predicciones(r["panel"], r):
                fila["banda_conformal_inferior_bs"] = fila["banda_conformal_superior_bs"] = ""
                if fila["modelo"] == "red":
                    bajo, alto = bandas[str(fila["h"])][fila["variable"]]["acumulado"]
                    fila["banda_conformal_inferior_bs"] = fila["nivel_predicho_bs"] * np.exp(bajo)
                    fila["banda_conformal_superior_bs"] = fila["nivel_predicho_bs"] * np.exp(alto)
                if escritor is None:
                    escritor = csv.DictWriter(archivo, fieldnames=list(fila), lineterminator="\n")
                    escritor.writeheader()
                escritor.writerow({k: ("" if isinstance(v, float) and np.isnan(v) else v) for k, v in fila.items()})


def _resumen_origen(r):
    return {
        "elegido": r["elegido"]["config"].nombre,
        "puntaje_validacion": r["elegido"]["puntaje_validacion"],
        "empresas_con_pronostico": len(r["predicciones"]["red"]),
        "segundos": round(r["segundos"], 1),
    }


def _graficos(resultados_v2, bandas, mejor_referencia, dir_img):
    principal = resultados_v2[evaluacion.ORIGEN_PRINCIPAL]
    panel = principal["panel"]
    rutas = []
    for empresa in EMPRESAS_GRAFICOS:
        if empresa not in panel.empresas or panel.fila(empresa) not in principal["predicciones"]["red"]:
            continue
        rutas.append(informe.graficar_empresa(
            panel, principal, panel.fila(empresa), bandas, mejor_referencia,
            Path(dir_img) / f"proyeccion_{empresa}.png", etiqueta_banda="Banda conformal 80 %", etiqueta_red="Red v2",
        ))
    return rutas


def cargar_universo_v2(ruta_snapshot, extraer, log=print, ruta_mostrada=None):
    ruta_snapshot = Path(ruta_snapshot)
    if extraer:
        hash_extraido = cuentas.guardar_snapshot_cuentas(cuentas.extraer_snapshot_cuentas(), ruta_snapshot)
        log(f"Snapshot v2 extraído en {ruta_snapshot} (sha256 {hash_extraido})")
    df_crudo, hash_snapshot = cuentas.cargar_snapshot_cuentas(ruta_snapshot)
    df = datos.filtrar_universo(df_crudo)
    resumen = resumir_datos_v2(df_crudo, df, ruta_mostrada or ruta_snapshot, hash_snapshot)
    return df, resumen


def ejecutar_v2(ruta_snapshot, ruta_snapshot_v1, dir_modelo, dir_modelo_v1, ruta_informe, dir_img,
                extraer=True, log=print, ruta_mostrada=None):
    inicio = time.perf_counter()
    df, resumen = cargar_universo_v2(ruta_snapshot, extraer, log, ruta_mostrada)
    df_v1_crudo, hash_v1 = datos.cargar_snapshot(ruta_snapshot_v1)
    panel_v1 = datos.construir_panel(datos.filtrar_universo(df_v1_crudo))
    log(f"Universo v2: {resumen['n_empresas']} empresas, {resumen['reportes_universo']} reportes.")

    etiquetas = (*ORIGENES_PRUEBA, *ORIGENES_CALIBRACION)
    resultados_v2 = backtest_v2(df, etiquetas, log=log)
    resultados_v1 = backtest_v1(panel_v1, etiquetas, log=log)
    reproduccion = reproduccion_v1(resultados_v1, Path(dir_modelo_v1) / "metricas.json")
    log(f"Experimento 1 reproducido exactamente: {'sí' if reproduccion['reproduce'] else 'NO'}.")

    prueba_v2 = [resultados_v2[e] for e in ORIGENES_PRUEBA]
    criterio_1 = evaluacion.veredicto(prueba_v2)
    criterio_2 = evaluar_criterios_2(resultados_v1, resultados_v2, log=log)
    bandas = {"v2": conformal_experimento(resultados_v2), "v1": conformal_experimento(resultados_v1)}
    for experimento, c in bandas.items():
        log(f"Cobertura conformal {experimento}: {c['cobertura_conformal']['global']['cobertura']:.3f} "
            f"(original {c['cobertura_original']['global']['cobertura']:.3f}).")

    salida = {
        "criterio_1": {"documento": "docs/ml/criterio_aceptacion.md", "veredicto": criterio_1},
        "criterio_2": criterio_2,
        "conformal": bandas,
        "reproduccion_v1": reproduccion,
        "snapshot_sha256": resumen["hash"],
        "snapshot_v1_sha256": hash_v1,
        "datos": resumen,
        "verificacion_esquemas": verificacion_esquemas(df),
        "cierres_por_origen": {e: tabla_cierres(resultados_v2[e]["panel"]) for e in etiquetas},
        "origenes_calibracion": {
            e: {"v2": _resumen_origen(resultados_v2[e]), "v1": _resumen_origen(resultados_v1[e])}
            for e in ORIGENES_CALIBRACION
        },
        "origenes": {},
    }
    for etiqueta in ORIGENES_PRUEBA:
        r = resultados_v2[etiqueta]
        bloque = _metricas_origen_json(r)
        bloque["empresas_evaluadas"] = sorted(r["panel"].empresas[e] for e in r["predicciones"]["red"])
        bloque["bandas_conformal"] = bandas["v2"]["bandas"][etiqueta]
        salida["origenes"][etiqueta] = bloque
    salida = _limpiar(salida)

    principal = resultados_v2[evaluacion.ORIGEN_PRINCIPAL]
    bandas_principal = bandas["v2"]["bandas"][evaluacion.ORIGEN_PRINCIPAL]
    mejor_referencia = criterio_2["propio"]["v2"]["veredicto"]["detalle"][evaluacion.ORIGEN_PRINCIPAL]["mejor_referencia"]
    graficos = _graficos(resultados_v2, bandas_principal, mejor_referencia, dir_img)

    dir_modelo = Path(dir_modelo)
    dir_modelo.mkdir(parents=True, exist_ok=True)
    _escribir_json(dir_modelo / "metricas.json", salida)
    _escribir_predicciones(dir_modelo / "predicciones_backtesting.csv", resultados_v2, bandas["v2"]["bandas"])
    duracion = time.perf_counter() - inicio
    config_final = _guardar_modelo_v2(dir_modelo, principal, resumen, _versiones(), bandas_principal, duracion)
    informe_v2.escribir_informe_v2(ruta_informe, salida, config_final, graficos, duracion)
    log(f"Criterio 1 (v2): {'CUMPLE' if criterio_1['cumple'] else 'NO CUMPLE'}; criterio 2 (v2): "
        f"{'CUMPLE' if criterio_2['propio']['v2']['veredicto']['cumple'] else 'NO CUMPLE'}. "
        f"Duración: {duracion / 60:.1f} min.")
    return {"veredicto": criterio_1, "criterio_2": criterio_2, "duracion": duracion, "config": config_final}
