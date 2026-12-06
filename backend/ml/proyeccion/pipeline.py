"""Ejecución completa: snapshot -> 4 evaluaciones -> modelo final -> artefactos e informe."""
import csv
import json
import platform
import time
from datetime import datetime
from pathlib import Path

import numpy as np

from . import datos, evaluacion, informe


def _limpiar(objeto):
    """NaN -> None para que el JSON sea estándar."""
    if isinstance(objeto, dict):
        return {str(k): _limpiar(v) for k, v in objeto.items()}
    if isinstance(objeto, (list, tuple)):
        return [_limpiar(v) for v in objeto]
    if isinstance(objeto, (float, np.floating)):
        return None if np.isnan(objeto) else float(objeto)
    if isinstance(objeto, np.integer):
        return int(objeto)
    return objeto


def _escribir_json(ruta, contenido):
    Path(ruta).write_text(json.dumps(_limpiar(contenido), ensure_ascii=False, indent=2), encoding="utf-8")


def _versiones():
    import matplotlib
    import pandas
    import torch

    return {
        "python": platform.python_version(),
        "torch": torch.__version__,
        "numpy": np.__version__,
        "pandas": pandas.__version__,
        "matplotlib": matplotlib.__version__,
    }


def resumir_datos(df_crudo, df, panel, ruta_snapshot, hash_snapshot):
    return {
        "ruta_snapshot": str(ruta_snapshot).replace("\\", "/"),
        "hash": hash_snapshot,
        "reportes_snapshot": len(df_crudo),
        "reportes_universo": len(df),
        "n_empresas": len(panel.empresas),
        "empresas": panel.empresas,
        "n_sectores": len(panel.sectores),
        "sectores": panel.sectores,
        "primer_trimestre": datos.etiqueta(panel.indice_inicial),
        "ultimo_trimestre": datos.etiqueta(panel.indice_final),
        "huecos": datos.contar_huecos(panel),
        "no_positivas": datos.contar_variaciones_no_positivas(panel),
        "variaciones_validas": int(np.all(np.isfinite(panel.variaciones), axis=2).sum()),
        "ventana_maxima": evaluacion.VENTANA_MAXIMA,
    }


def _metricas_origen_json(r):
    etiqueta_familia = {t: c["config"].nombre for t, c in r["por_familia"].items()}
    return {
        "seleccion": [
            {
                "config": c["config"].a_dict(), "nombre": c["config"].nombre,
                "puntaje_validacion": c["puntaje_validacion"], "epocas_por_semilla": c["epocas"],
                "n_ventanas_entrenamiento_interno": c["n_entrenamiento"],
                "n_ventanas_validacion": c["n_validacion"],
            }
            for c in r["candidatos"]
        ],
        "elegido": r["elegido"]["config"].nombre,
        "mejor_por_familia": etiqueta_familia,
        "n_ventanas_entrenamiento_final": r["n_entrenamiento_final"],
        "empresas_evaluadas": [],  # se completa afuera con los códigos
        "mae_variacion_h1_promedio": r["mae_h1"],
        "metricas": r["metricas"],
        "bandas_red": r["elegido"]["bandas"],
    }


def _filas_predicciones(panel, r):
    origen = r["origen"]
    pos = panel.posicion(origen)
    bandas = r["elegido"]["bandas"]
    for modelo, por_fila in r["predicciones"].items():
        for e, pred in por_fila.items():
            for v, variable in enumerate(datos.VARIABLES):
                nivel_origen = panel.niveles[e, pos, v]
                acumulado = np.cumsum(pred[:, v])
                for h in range(1, len(pred) + 1):
                    p = pos + h
                    hay_real = p < panel.niveles.shape[1]
                    fila = {
                        "origen": datos.etiqueta(origen), "empresa": panel.empresas[e],
                        "sector": panel.sector_de_empresa[e], "modelo": modelo, "h": h,
                        "trimestre": datos.etiqueta(origen + h), "variable": variable,
                        "variacion_predicha": pred[h - 1, v],
                        "variacion_real": panel.variaciones[e, p, v] if hay_real else np.nan,
                        "nivel_origen_bs": 1000 * nivel_origen,
                        "nivel_predicho_bs": 1000 * nivel_origen * np.exp(acumulado[h - 1]),
                        "nivel_real_bs": 1000 * panel.niveles[e, p, v] if hay_real else np.nan,
                        "banda_inferior_bs": "", "banda_superior_bs": "",
                    }
                    if modelo == "red":
                        bajo, alto = bandas[str(h)][variable]["acumulado"]
                        fila["banda_inferior_bs"] = fila["nivel_predicho_bs"] * np.exp(bajo)
                        fila["banda_superior_bs"] = fila["nivel_predicho_bs"] * np.exp(alto)
                    yield fila


def _guardar_modelo(dir_modelo, panel, principal, resumen, versiones):
    import torch

    elegido = principal["elegido"]
    config = elegido["config"]
    entrenado = principal["entrenado_elegido"]
    dir_modelo = Path(dir_modelo)
    dir_modelo.mkdir(parents=True, exist_ok=True)
    torch.save(
        {
            "config": config.a_dict(), "horizonte": evaluacion.HORIZONTE,
            "n_sectores": len(panel.sectores),
            "estados": [red.state_dict() for red in entrenado["redes"]],
        },
        dir_modelo / "pesos.pt",
    )
    _escribir_json(dir_modelo / "escalador.json", entrenado["escalador"].a_dict())
    config_json = {
        "version": "v1",
        "fecha_entrenamiento": datetime.now().isoformat(timespec="seconds"),
        "origen_entrenamiento": evaluacion.ORIGEN_PRINCIPAL,
        "datos_hasta": evaluacion.ORIGEN_PRINCIPAL,
        "arquitectura": {
            "tipo": config.tipo,
            "descripcion": (
                "MLP: rezagos aplanados + extras -> 2 capas ocultas ReLU + dropout -> H*3"
                if config.tipo == "mlp" else
                "GRU(1 capa) sobre rezagos; último estado + extras -> capa oculta ReLU + dropout -> H*3"
            ),
            "oculto": config.oculto,
            "entradas": {
                "rezagos": f"{config.ventana} x 3 variaciones logarítmicas (activo, pasivo, patrimonio)",
                "extras": "trimestre del año del primer trimestre pronosticado (one-hot 4) + sector (one-hot)",
            },
            "salidas": f"{evaluacion.HORIZONTE} horizontes x 3 variables (pronóstico directo)",
        },
        "hiperparametros": {
            **config.a_dict(),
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
        "criterio_seleccion": "mínimo MAE medio de la variación (celdas h x variable) en la validación interna O-3..O",
        "n_ventanas_entrenamiento": entrenado["n_entrenamiento"],
        "escalado": "robusto por variable (mediana, IQR/1.349), ajustado solo con entrenamiento",
        "incertidumbre": {
            "metodo": "cuantiles 10/90 de residuos acumulados (suma de variaciones 1..h) en la validación interna",
            "bandas": elegido["bandas"],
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


def ejecutar(ruta_snapshot, dir_modelo, ruta_informe, dir_img, extraer=True, log=print, ruta_mostrada=None):
    """`ruta_mostrada`: cómo se cita el snapshot en el informe y los metadatos."""
    inicio = time.perf_counter()
    ruta_snapshot = Path(ruta_snapshot)
    if extraer:
        hash_extraido = datos.guardar_snapshot(datos.extraer_snapshot(), ruta_snapshot)
        log(f"Snapshot extraído en {ruta_snapshot} (sha256 {hash_extraido})")
    df_crudo, hash_snapshot = datos.cargar_snapshot(ruta_snapshot)
    df = datos.filtrar_universo(df_crudo)
    panel = datos.construir_panel(df)
    resumen = resumir_datos(df_crudo, df, panel, ruta_mostrada or ruta_snapshot, hash_snapshot)
    log(f"Universo: {resumen['n_empresas']} empresas, {resumen['reportes_universo']} reportes, "
        f"{resumen['huecos']} huecos.")

    resultados = []
    for etiqueta in (evaluacion.ORIGEN_PRINCIPAL, *evaluacion.ORIGENES_ROBUSTEZ):
        log(f"Origen {etiqueta}:")
        r = evaluacion.evaluar_origen(panel, datos.parsear_trimestre(etiqueta), log=log)
        log(f"  elegido {r['elegido']['config'].nombre}; MAE h1: "
            + ", ".join(f"{m}={v:.4f}" for m, v in r["mae_h1"].items()))
        resultados.append(r)
    ver = evaluacion.veredicto(resultados)
    versiones = _versiones()

    principal = resultados[0]
    config_final = _guardar_modelo(dir_modelo, panel, principal, resumen, versiones)

    metricas = {
        "criterio": "docs/ml/criterio_aceptacion.md",
        "veredicto": ver,
        "snapshot_sha256": hash_snapshot,
        "datos": {k: v for k, v in resumen.items() if k not in ("empresas",)},
        "origenes": {},
    }
    for r in resultados:
        bloque = _metricas_origen_json(r)
        bloque["empresas_evaluadas"] = [panel.empresas[e] for e in r["filas_evaluadas"]]
        metricas["origenes"][datos.etiqueta(r["origen"])] = bloque
    _escribir_json(Path(dir_modelo) / "metricas.json", metricas)

    with open(Path(dir_modelo) / "predicciones_backtesting.csv", "w", newline="", encoding="utf-8") as archivo:
        escritor = None
        for r in resultados:
            for fila in _filas_predicciones(panel, r):
                if escritor is None:
                    escritor = csv.DictWriter(archivo, fieldnames=list(fila), lineterminator="\n")
                    escritor.writeheader()
                escritor.writerow({k: ("" if isinstance(v, float) and np.isnan(v) else v) for k, v in fila.items()})

    mejor_ref = ver["detalle"][evaluacion.ORIGEN_PRINCIPAL]["mejor_referencia"]
    graficos = [
        informe.graficar_empresa(panel, principal, e, principal["elegido"]["bandas"], mejor_ref,
                                 Path(dir_img) / f"proyeccion_{panel.empresas[e]}.png")
        for e in informe.elegir_empresas(panel, principal)
    ]
    duracion = time.perf_counter() - inicio
    informe.escribir_informe(ruta_informe, panel, resultados, ver, resumen, graficos, config_final, duracion)
    log(f"Veredicto: {'CUMPLE' if ver['cumple'] else 'NO CUMPLE'} el criterio. Duración: {duracion / 60:.1f} min.")
    return {"veredicto": ver, "resultados": resultados, "duracion": duracion}
