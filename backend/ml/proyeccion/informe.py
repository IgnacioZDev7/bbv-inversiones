"""Gráficos (PNG) e informe markdown de la red de proyección."""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from . import datos  # noqa: E402
from .evaluacion import HORIZONTE, ORIGEN_PRINCIPAL, ORIGENES_ROBUSTEZ  # noqa: E402

NOMBRES_MODELO = {
    "red": "Red elegida",
    "mlp": "Mejor MLP",
    "gru": "Mejor GRU",
    "naive": "Naive",
    "naive_estacional": "Naive estacional",
    "promedio_4": "Promedio últimas 4",
}
REFERENCIAS = ("naive", "naive_estacional", "promedio_4")
NOMBRES_VARIABLE = {"activo": "Activo", "pasivo": "Pasivo", "patrimonio": "Patrimonio"}

# Paleta de referencia (slots categóricos 1 y 2) y tintas de texto.
COLOR_RED = "#257de0"
COLOR_BANDA = "#cce3fd"
COLOR_REFERENCIA = "#f47230"
TINTA = "#191919"
TINTA_SECUNDARIA = "#666666"


def _f(valor, decimales=4):
    if valor is None or (isinstance(valor, float) and np.isnan(valor)):
        return "—"
    return f"{valor:.{decimales}f}"


def _bs(valor):
    if valor is None or (isinstance(valor, float) and np.isnan(valor)):
        return "—"
    return f"{valor:,.0f}".replace(",", ".")


def _pct(valor):
    if valor is None or (isinstance(valor, float) and np.isnan(valor)):
        return "—"
    return f"{100 * valor:.0f} %"


# ---------------------------------------------------------------------------
# Gráficos
# ---------------------------------------------------------------------------

def elegir_empresas(panel, resultado, cantidad=4, obligatoria="DIN"):
    """DIN y, de otros sectores (de más a menos empresas evaluadas), la de
    mayor activo en el origen."""
    filas = resultado["filas_evaluadas"]
    pos = panel.posicion(resultado["origen"])
    elegidas = [panel.fila(obligatoria)] if obligatoria in panel.empresas and panel.fila(obligatoria) in filas else []
    sectores_usados = {panel.sector_de_empresa[e] for e in elegidas}
    por_sector = {}
    for e in filas:
        por_sector.setdefault(panel.sector_de_empresa[e], []).append(e)
    for sector in sorted(por_sector, key=lambda s: (-len(por_sector[s]), s)):
        if len(elegidas) >= cantidad:
            break
        if sector in sectores_usados:
            continue
        elegidas.append(max(por_sector[sector], key=lambda e: panel.niveles[e, pos, 0]))
        sectores_usados.add(sector)
    return elegidas


def graficar_empresa(panel, resultado, fila, bandas, mejor_referencia, ruta, etiqueta_banda="Banda 10–90 %",
                     etiqueta_red="Red"):
    origen = resultado["origen"]
    pos = panel.posicion(origen)
    inicio = max(0, pos - 11)
    fin = min(panel.niveles.shape[1] - 1, pos + HORIZONTE)
    x_hist = np.arange(inicio, fin + 1)
    x_pred = np.arange(pos, pos + HORIZONTE + 1)
    etiquetas = {p: datos.etiqueta(panel.indice_inicial + p) for p in range(inicio, pos + HORIZONTE + 1)}

    fig, ejes = plt.subplots(1, 3, figsize=(13, 3.8), constrained_layout=True)
    for v, (variable, eje) in enumerate(zip(datos.VARIABLES, ejes)):
        a_millones = 1000 / 1e6  # miles de Bs -> millones de Bs
        nivel_origen = panel.niveles[fila, pos, v]
        red = resultado["predicciones"]["red"][fila][:, v]
        ref = resultado["predicciones"][mejor_referencia][fila][:, v]
        acumulado = np.concatenate([[0.0], np.cumsum(red)])
        bajo = np.concatenate([[0.0], [bandas[str(h)][variable]["acumulado"][0] for h in range(1, HORIZONTE + 1)]])
        alto = np.concatenate([[0.0], [bandas[str(h)][variable]["acumulado"][1] for h in range(1, HORIZONTE + 1)]])
        nivel_red = nivel_origen * np.exp(acumulado) * a_millones
        nivel_ref = nivel_origen * np.exp(np.concatenate([[0.0], np.cumsum(ref)])) * a_millones

        eje.fill_between(x_pred, nivel_origen * np.exp(acumulado + bajo) * a_millones,
                         nivel_origen * np.exp(acumulado + alto) * a_millones,
                         color=COLOR_BANDA, linewidth=0, label=etiqueta_banda)
        reales = panel.niveles[fila, inicio:fin + 1, v] * a_millones
        eje.plot(x_hist, reales, color=TINTA, linewidth=2, marker="o", markersize=4, label="Real")
        eje.plot(x_pred, nivel_ref, color=COLOR_REFERENCIA, linewidth=2, linestyle="--",
                 label=NOMBRES_MODELO[mejor_referencia])
        eje.plot(x_pred, nivel_red, color=COLOR_RED, linewidth=2, marker="o", markersize=4, label=etiqueta_red)
        eje.axvline(pos, color=TINTA_SECUNDARIA, linewidth=1, linestyle=":")
        eje.set_title(NOMBRES_VARIABLE[variable], color=TINTA, fontsize=11)
        marcas = list(range(inicio, pos + HORIZONTE + 1, 2))
        eje.set_xticks(marcas)
        eje.set_xticklabels([etiquetas[p] for p in marcas], rotation=45, ha="right", fontsize=8,
                            color=TINTA_SECUNDARIA)
        eje.tick_params(axis="y", labelsize=8, colors=TINTA_SECUNDARIA)
        eje.grid(axis="y", color="#e5e5e5", linewidth=0.8)
        for lado in ("top", "right"):
            eje.spines[lado].set_visible(False)
        for lado in ("left", "bottom"):
            eje.spines[lado].set_color("#bbbbbb")
        if v == 0:
            eje.set_ylabel("Millones de Bs", color=TINTA_SECUNDARIA, fontsize=9)
    ejes[0].legend(fontsize=8, frameon=False, loc="best")
    empresa = panel.empresas[fila]
    fig.suptitle(f"{empresa} ({panel.sector_de_empresa[fila]}) — origen {datos.etiqueta(origen)}: "
                 f"predicho vs. real", color=TINTA, fontsize=12)
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(ruta, dpi=120)
    plt.close(fig)
    return ruta


# ---------------------------------------------------------------------------
# Informe markdown
# ---------------------------------------------------------------------------

def _tabla_h1(resultados, ver):
    lineas = [
        "| Origen | Red (config.) | Red | Naive | Naive estacional | Promedio 4 | Mejor referencia | ¿Mejora? |",
        "|---|---|---:|---:|---:|---:|---|---|",
    ]
    for r in resultados:
        etiqueta = datos.etiqueta(r["origen"])
        d = ver["detalle"][etiqueta]
        lineas.append(
            f"| {etiqueta}{' (principal)' if etiqueta == ORIGEN_PRINCIPAL else ''} "
            f"| {r['elegido']['config'].nombre} | {_f(r['mae_h1']['red'], 5)} "
            + " ".join(f"| {_f(r['mae_h1'][ref], 5)}" for ref in REFERENCIAS)
            + f" | {NOMBRES_MODELO[d['mejor_referencia']]} | {'Sí' if d['mejora'] else 'No'} |"
        )
    return "\n".join(lineas)


def _tabla_variacion(r):
    lineas = [
        "| h | Modelo | Activo | Pasivo | Patrimonio | Promedio | n (act/pas/pat) |",
        "|---|---|---:|---:|---:|---:|---|",
    ]
    for h in range(1, HORIZONTE + 1):
        for modelo in r["predicciones"]:
            celdas = r["metricas"][modelo][str(h)]
            if all(celdas[v]["n_variacion"] == 0 for v in datos.VARIABLES):
                continue
            valores = [celdas[v]["mae_variacion"] for v in datos.VARIABLES]
            n = "/".join(str(celdas[v]["n_variacion"]) for v in datos.VARIABLES)
            lineas.append(f"| {h} | {NOMBRES_MODELO[modelo]} | " + " | ".join(_f(x) for x in valores)
                          + f" | {_f(float(np.mean(valores)))} | {n} |")
    return "\n".join(lineas)


def _tabla_niveles(r):
    lineas = [
        "| h | Modelo | MAE activo (Bs) | MAE pasivo (Bs) | MAE patrimonio (Bs) | sMAPE act. | sMAPE pas. | sMAPE pat. |",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for h in range(1, HORIZONTE + 1):
        for modelo in ("red", *REFERENCIAS):
            celdas = r["metricas"][modelo][str(h)]
            if all(celdas[v]["n_nivel"] == 0 for v in datos.VARIABLES):
                continue
            lineas.append(
                f"| {h} | {NOMBRES_MODELO[modelo]} | "
                + " | ".join(_bs(celdas[v]["mae_nivel_bs"]) for v in datos.VARIABLES) + " | "
                + " | ".join(f"{_f(celdas[v]['smape_nivel'], 2)} %" for v in datos.VARIABLES) + " |"
            )
    return "\n".join(lineas)


def _tabla_cobertura(resultados):
    lineas = ["| Origen | h | Activo | Pasivo | Patrimonio |", "|---|---|---:|---:|---:|"]
    for r in resultados:
        for h in range(1, HORIZONTE + 1):
            celdas = r["metricas"]["red"][str(h)]
            if all(celdas[v]["n_nivel"] == 0 for v in datos.VARIABLES):
                continue
            lineas.append(f"| {datos.etiqueta(r['origen'])} | {h} | "
                          + " | ".join(_pct(celdas[v].get("cobertura_banda")) for v in datos.VARIABLES) + " |")
    return "\n".join(lineas)


def _cobertura_media(resultados):
    """Promedio ponderado por pares de la cobertura de la banda de la red."""
    dentro, total = 0.0, 0
    for r in resultados:
        for h in range(1, HORIZONTE + 1):
            for v in datos.VARIABLES:
                celda = r["metricas"]["red"][str(h)][v]
                if celda["n_nivel"] and "cobertura_banda" in celda:
                    dentro += celda["cobertura_banda"] * celda["n_nivel"]
                    total += celda["n_nivel"]
    return dentro / total if total else float("nan")


def _tabla_seleccion(r):
    lineas = ["| Configuración | Puntaje validación (MAE variación) | Épocas por semilla | Elegida |",
              "|---|---:|---|---|"]
    for c in r["candidatos"]:
        elegida = "**sí**" if c is r["elegido"] else ""
        lineas.append(f"| {c['config'].nombre} | {_f(c['puntaje_validacion'])} | {c['epocas']} | {elegida} |")
    return "\n".join(lineas)


def _tabla_datos(resultados):
    lineas = [
        "| Origen | Config. elegida | Ventanas entren. interno (≤ O−4) | Ventanas validación (O−3..O) "
        "| Ventanas entren. final (≤ O) | Empresas evaluadas |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for r in resultados:
        e = r["elegido"]
        lineas.append(
            f"| {datos.etiqueta(r['origen'])} | {e['config'].nombre} | {e['n_entrenamiento']} "
            f"| {e['n_validacion']} | {r['n_entrenamiento_final'][e['config'].tipo]} | {len(r['filas_evaluadas'])} |"
        )
    return "\n".join(lineas)


def escribir_informe(ruta, panel, resultados, ver, resumen, graficos, config_final, duracion):
    principal = resultados[0]
    cumple = ver["cumple"]
    d_principal = ver["detalle"][ORIGEN_PRINCIPAL]
    if cumple:
        primera = "**La red SÍ cumple el criterio de aceptación fijado.**"
    else:
        primera = "**La red NO cumple el criterio de aceptación fijado.**"
    ganados = ver["robustez_ganados"]

    texto = f"""# Informe de la red neuronal de proyección financiera

## 1. Resumen y veredicto

{primera}

- **Criterio** (docs/ml/criterio_aceptacion.md, fijado antes de entrenar): la red debe mejorar el MAE de la variación logarítmica en h = 1 (promedio de activo, pasivo y patrimonio) frente a la **mejor** referencia en el origen principal 2025-T4 **y** en al menos 2 de los 3 orígenes de robustez.
- **Origen principal 2025-T4:** red {_f(d_principal['mae_red'], 5)} vs. mejor referencia ({NOMBRES_MODELO[d_principal['mejor_referencia']]}) {_f(d_principal['mae_mejor_referencia'], 5)} → {'mejora' if d_principal['mejora'] else 'no mejora'}.
- **Robustez:** la red mejora en {ganados} de {ver['robustez_total']} orígenes.
- **Veredicto:** {'cumple' if cumple else 'no cumple'}. Se informa tal cual, sin cambiar el criterio.
- **Modelo elegido** (por validación interna del origen 2025-T4, no por 2026): `{principal['elegido']['config'].nombre}` ({'perceptrón multicapa' if principal['elegido']['config'].tipo == 'mlp' else 'red recurrente GRU'}), ensamble de {len(config_final['semillas'])} semillas.

MAE de la variación logarítmica en h = 1, promedio de las 3 variables (mismo conjunto de pares para todos los modelos):

{_tabla_h1(resultados, ver)}

Una variación logarítmica de 0,05 equivale aproximadamente a un error de ±5 % en el cambio trimestral.

## 2. Datos usados

- **Fuente:** `ReporteFinanciero` en estado `PROCESADO` (totales `total_activo`, `total_pasivo`, `total_patrimonio` en miles de Bs), extraídos a un snapshot CSV.
  - Snapshot: `{resumen['ruta_snapshot']}`, SHA-256 `{resumen['hash']}`.
  - Reportes en el snapshot: {resumen['reportes_snapshot']} (todas las empresas); en el universo: {resumen['reportes_universo']}.
- **Universo:** {resumen['n_empresas']} empresas de {resumen['n_sectores']} sectores. Se excluyen BIT (titularizadora) y CJN (cooperativa). AGU y MSC entrenan con su historia pero no se evalúan en 2026.
- **Periodo:** {resumen['primer_trimestre']} a {resumen['ultimo_trimestre']}.
- **Huecos:** {resumen['huecos']} trimestres faltantes dentro de la vida observada de las empresas (reportes en `REVISION`, `ERROR` o ausentes). No se rellenan: las ventanas no los cruzan.
- **Variaciones inexistentes por valores ≤ 0:** activo {resumen['no_positivas']['activo']}, pasivo {resumen['no_positivas']['pasivo']}, patrimonio {resumen['no_positivas']['patrimonio']}. Si x_t o x_{{t−1}} es ≤ 0 (p. ej. patrimonio negativo), la variación no existe y se trata como hueco de esa variable.{' En los datos actuales no hay ninguno.' if not any(resumen['no_positivas'].values()) else ''}
- **Trimestres con las 3 variaciones calculables** (empresa × trimestre): {resumen['variaciones_validas']}.

Ventanas y empresas por origen (configuración elegida en cada uno):

{_tabla_datos(resultados)}

Una ventana es una (empresa, trimestre de origen) con todos sus rezagos disponibles. Las empresas evaluadas son las que tienen una ventana completa de {resumen['ventana_maxima']} variaciones hasta el origen (la necesitan todas las redes de la búsqueda y las referencias), dato real y dato del origen.

## 3. Método

### 3.1 Objetivo y features
- Objetivo: variación logarítmica trimestral `log(x_t / x_{{t−1}})` de activo, pasivo y patrimonio.
- Features: rezagos de las variaciones de las 3 variables (ventana de 4 o 6 trimestres, elegida en validación), trimestre del año del primer trimestre pronosticado (one-hot) y sector (one-hot, {resumen['n_sectores']} sectores).
- Escalado robusto por variable (mediana e IQR/1,349), ajustado **solo con las ventanas de entrenamiento de cada corrida**. Los rezagos escalados se recortan a ±5 para limitar el efecto de variaciones extremas en bases chicas.

### 3.2 Modelos
- **MLP:** entrada aplanada → 2 capas ocultas ReLU con dropout 0,1 → 12 salidas (4 horizontes × 3 variables).
- **GRU:** la secuencia de rezagos pasa por una GRU de una capa; su último estado se concatena con trimestre y sector → capa oculta ReLU → 12 salidas.
- Pérdida L1 enmascarada sobre los objetivos escalados (los objetivos inexistentes no cuentan). L1 estima la mediana, coherente con evaluar por MAE.
- Adam (tasa 1e-3, decaimiento 1e-4), lotes de 128, hasta 300 épocas, early stopping con paciencia de 30 sobre la validación interna.
- PyTorch en CPU, semillas fijas (`random`, `numpy`, `torch`) y `torch.use_deterministic_algorithms(True)`. Cada configuración es un ensamble de 3 semillas ({', '.join(str(s) for s in config_final['semillas'])}); la predicción es el promedio.
- Búsqueda pequeña: 8 configuraciones (MLP con 32 o 64 neuronas, GRU con 16 o 32, cada una con ventana 4 o 6).

### 3.3 Pronóstico multi-paso: directo
Se usa pronóstico **directo multi-salida** (h = 1..4 a la vez). Razones: (1) no realimenta predicciones propias, así que el error de un paso no contamina la entrada del siguiente; (2) cada horizonte se ajusta a su propio objetivo; (3) los residuos de validación por horizonte dan directamente las bandas. El costo es que no extiende más allá de 4 trimestres sin otro mecanismo.

### 3.4 Validación sin fuga
Para cada origen O:
1. **Validación interna:** se entrena con objetivos de trimestres ≤ O−4 y se valida con las ventanas de origen O−4..O−1, cuyos objetivos caen en O−3..O. El puntaje es el promedio, sobre las celdas (horizonte, variable), del MAE de la variación. Se elige la configuración de menor puntaje; también la mejor de cada familia (MLP y GRU) para informar.
2. **Reentrenamiento:** con todos los objetivos ≤ O, la configuración elegida y el número de épocas hallado por early stopping (por semilla).
3. **Pronóstico:** con la ventana que termina en O; la ventana de pronóstico no lleva objetivos.

Nunca se usa el periodo de prueba (después de O) para elegir nada.

### 3.5 Referencias
- **Naive:** nivel = último valor del origen (variación 0).
- **Naive estacional:** la variación de cada trimestre es la del mismo trimestre del año anterior (O+h−4); el nivel se encadena desde el origen.
- **Promedio de las últimas 4 variaciones:** constante y encadenada; exige las 4.
- Si falta un dato que la referencia necesita, la predicción queda vacía (no se rellena) y el par sale de la evaluación **para todos los modelos**. Como toda empresa evaluada tiene al menos 4 variaciones seguidas hasta el origen, en la práctica las referencias siempre tienen sus datos.

### 3.6 Métricas
Por origen, horizonte y variable:
- MAE de la variación logarítmica: la del trimestre h vs. h−1 de la trayectoria predicha, contra `log(x_{{O+h}} / x_{{O+h−1}})` real.
- MAE de niveles en Bs (miles × 1000): nivel predicho = x_O · exp(suma de variaciones 1..h).
- sMAPE de niveles: 100 · media(2|r − p| / (|r| + |p|)). No se usa MAPE.
- Solo pares (empresa, trimestre) con valor real y valor del origen, y el **mismo conjunto de pares** para la red y las referencias.

### 3.7 Incertidumbre
Bandas por horizonte con los cuantiles 10 % y 90 % de los residuos (real − predicho) de la **validación interna** del modelo elegido (entrenado con datos ≤ O−4). El residuo se calcula sobre la **suma** de variaciones 1..h, de modo que el error se acumula en el espacio logarítmico; luego se lleva a niveles: banda = x_O · exp(suma predicha + cuantil). Es una banda nominal del 80 %; su cobertura real en la prueba se muestra en la sección 4.3. Con pocos residuos para h = 4 (solo el origen O−4 los aporta), las bandas largas son menos estables.

## 4. Resultados

### 4.1 Selección por origen (validación interna)
"""
    for r in resultados:
        texto += f"\n**Origen {datos.etiqueta(r['origen'])}**\n\n{_tabla_seleccion(r)}\n"

    texto += "\n### 4.2 Red vs. referencias por origen, horizonte y variable\n"
    for r in resultados:
        etiqueta = datos.etiqueta(r["origen"])
        nota = " Para 2026-T4 no hay datos publicados: el horizonte 4 no se evalúa." if etiqueta == ORIGEN_PRINCIPAL else ""
        texto += (f"\n#### Origen {etiqueta}{' (principal)' if etiqueta == ORIGEN_PRINCIPAL else ''}\n\n"
                  f"Empresas evaluadas: {len(r['filas_evaluadas'])}.{nota}\n\n"
                  f"MAE de la variación logarítmica:\n\n{_tabla_variacion(r)}\n\n"
                  f"Niveles (MAE en Bs y sMAPE):\n\n{_tabla_niveles(r)}\n")

    texto += f"""
### 4.3 Cobertura de la banda 10–90 % en la prueba (nominal 80 %)

{_tabla_cobertura(resultados)}

## 5. Gráficos: predicho vs. real (origen 2025-T4)

Nivel en millones de Bs. Línea negra: real; azul: red con su banda 10–90 %; naranja punteada: la mejor referencia del origen principal ({NOMBRES_MODELO[d_principal['mejor_referencia']]}). La línea vertical marca el origen.

"""
    for grafico in graficos:
        texto += f"![{Path(grafico).stem}](img/{Path(grafico).name})\n\n"

    texto += f"""## 6. Limitaciones

- **Series cortas:** como máximo ~50 trimestres por empresa y {resumen['n_empresas']} empresas. Una red global aprovecha todas, pero el volumen sigue siendo chico para una red neuronal; por eso se usó una búsqueda pequeña y ensambles.
- **Muestra de evaluación chica:** cada origen evalúa entre {min(len(r['filas_evaluadas']) for r in resultados)} y {max(len(r['filas_evaluadas']) for r in resultados)} empresas por horizonte. Diferencias de milésimas en el MAE pueden no ser significativas.
- **Variaciones ruidosas en bases chicas:** el pasivo de algunas empresas es muy pequeño frente al activo (p. ej. VAH), y su variación logarítmica salta mucho sin que sea un error contable. Esas observaciones dominan el MAE del pasivo.
- **Acumulación del error:** los niveles a h > 1 acumulan el error de cada paso; las bandas se ensanchan y, para h = 4, se estiman con pocos residuos.
- **Bandas angostas:** la cobertura media de la banda 10–90 % en la prueba fue {_pct(_cobertura_media(resultados))} (nominal 80 %). Los residuos de un solo año de validación interna no capturan bien la dispersión de otros años; las bandas deben leerse como orientativas.
- **Sin variables exógenas:** la red solo ve la historia de las 3 variables, el trimestre y el sector. No conoce inflación, tipo de cambio, emisiones de deuda ni eventos de cada empresa, que explican buena parte de los saltos.
- **Empresas fuera de la evaluación:** las que no tienen {resumen['ventana_maxima']} variaciones seguidas hasta el origen (series que empiezan tarde o con huecos recientes) no se evalúan. AGU y MSC no se evalúan en 2026 por regla.
- **2026-T4 no publicado:** el backtesting principal cubre h = 1..3.
- **Modelo guardado:** es el reentrenado con datos ≤ 2025-T4 (el del backtesting principal). Para producción convendría reentrenarlo con datos hasta 2026-T3.

## 7. Reproducción

```
cd backend
venv/Scripts/python.exe -m pip install -r requirements/ml.txt
venv/Scripts/python.exe manage.py entrenar_proyeccion                 # extrae el snapshot de la BD (solo lectura) y corre todo
venv/Scripts/python.exe manage.py entrenar_proyeccion --desde-snapshot  # usa el snapshot existente, sin la BD
```

Artefactos en `backend/ml_models/proyeccion/v1/`: `pesos.pt`, `escalador.json`, `config.json`, `metricas.json` y `predicciones_backtesting.csv`. Duración de esta corrida: {duracion / 60:.1f} minutos en CPU.
"""
    Path(ruta).parent.mkdir(parents=True, exist_ok=True)
    Path(ruta).write_text(texto, encoding="utf-8")
    return Path(ruta)
