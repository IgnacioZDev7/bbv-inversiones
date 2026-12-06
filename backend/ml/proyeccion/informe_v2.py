"""Informe markdown del experimento 2 (docs/ml/informe_red_neuronal_v2.md).

Se arma solo con el diccionario que se guarda en
ml_models/proyeccion/v2/metricas.json (más la config del modelo y las rutas de
los gráficos), así que se puede regenerar sin volver a entrenar.
"""
from pathlib import Path

import numpy as np

from . import datos
from .evaluacion import HORIZONTE, ORIGEN_PRINCIPAL, ORIGENES_ROBUSTEZ
from .informe import NOMBRES_MODELO, REFERENCIAS, _f, _pct

ORIGENES = (ORIGEN_PRINCIPAL, *ORIGENES_ROBUSTEZ)
NOMBRES_CANAL = {
    "rentabilidad": "utilidad del trimestre / patrimonio (cierre confiable) o Resultados de la Gestión acumulado / patrimonio (cierre dudoso)",
    "cambio_resultado": "cambio trimestral de Resultados de la Gestión / patrimonio",
    "disponibilidades": "disponibilidades / activo",
}
MESES = {3: "marzo", 6: "junio", 9: "septiembre", 12: "diciembre"}


def _origen(etiqueta):
    return f"{etiqueta} (principal)" if etiqueta == ORIGEN_PRINCIPAL else etiqueta


def _si_no(valor):
    return "Sí" if valor else "No"


def _signo(valor, decimales=5):
    if valor is None:
        return "—"
    if valor != 0 and abs(valor) < 0.5 * 10 ** -decimales:
        return f"{valor:+.1e}"  # no mostrar +0.00000 cuando no es cero
    return f"{valor:+.{decimales}f}"


# ---------------------------------------------------------------------------
# Tablas
# ---------------------------------------------------------------------------

def _tabla_criterio(evaluacion_v1, evaluacion_v2, titulo_metrica):
    lineas = [
        f"| Origen | Exp. 1 | Exp. 2 | Naive | Naive estacional | Promedio 4 | Mejor referencia | ¿Exp. 2 mejora? | ¿Exp. 1 mejora? | Pares ({titulo_metrica}) |",
        "|---|---:|---:|---:|---:|---:|---|---|---|---:|",
    ]
    for etiqueta in ORIGENES:
        mae_v2, mae_v1 = evaluacion_v2["mae"][etiqueta], evaluacion_v1["mae"][etiqueta]
        d_v2 = evaluacion_v2["veredicto"]["detalle"][etiqueta]
        d_v1 = evaluacion_v1["veredicto"]["detalle"][etiqueta]
        lineas.append(
            f"| {_origen(etiqueta)} | {_f(mae_v1['red'], 5)} | {_f(mae_v2['red'], 5)} | "
            + " | ".join(_f(mae_v2[r], 5) for r in REFERENCIAS)
            + f" | {NOMBRES_MODELO[d_v2['mejor_referencia']]} | {_si_no(d_v2['mejora'])} | {_si_no(d_v1['mejora'])}"
            + f" | {evaluacion_v2['n_pares'][etiqueta]} |"
        )
    return "\n".join(lineas)


def _tabla_h1(mae_v1, mae_v2):
    lineas = [
        "| Origen | Exp. 1 | Exp. 2 | Naive | Naive estacional | Promedio 4 | Mejor referencia | ¿Exp. 2 mejora? |",
        "|---|---:|---:|---:|---:|---:|---|---|",
    ]
    for etiqueta in ORIGENES:
        refs = {r: mae_v2[etiqueta][r] for r in REFERENCIAS}
        mejor = min(refs, key=refs.get)
        lineas.append(
            f"| {_origen(etiqueta)} | {_f(mae_v1[etiqueta]['red'], 5)} | {_f(mae_v2[etiqueta]['red'], 5)} | "
            + " | ".join(_f(refs[r], 5) for r in REFERENCIAS)
            + f" | {NOMBRES_MODELO[mejor]} | {_si_no(mae_v2[etiqueta]['red'] < refs[mejor])} |"
        )
    return "\n".join(lineas)


def _fila_bootstrap(nombre, b):
    return (f"| {nombre} | {_f(b['mae_red'], 5)} | {_f(b['mae_referencia'], 5)} | {_signo(b['diferencia'])} | "
            f"{_signo(b['media_replicas'])} | [{_signo(b['ic_inferior'])}, {_signo(b['ic_superior'])}] | "
            f"{_si_no(b['ic_superior'] < 0)} | {b['n_empresas']} | {b['n_pares']} |")


def _tabla_bootstrap(c2, con_interseccion=True):
    lineas = [
        "| Comparación | MAE modelo | MAE comparado | Diferencia (punto) | Media de réplicas | IC 95 % | ¿IC < 0? | Empresas | Pares |",
        "|---|---:|---:|---:|---:|---|---|---:|---:|",
        _fila_bootstrap("Exp. 2 − mejor referencia (pares propios, **oficial**)", c2["propio"]["v2"]["bootstrap"]),
        _fila_bootstrap("Exp. 1 − mejor referencia (pares propios, comparación)", c2["propio"]["v1"]["bootstrap"]),
    ]
    if con_interseccion:
        lineas += [
            _fila_bootstrap("Exp. 2 − mejor referencia (intersección)", c2["interseccion"]["v2"]["bootstrap"]),
            _fila_bootstrap("Exp. 1 − mejor referencia (intersección)", c2["interseccion"]["v1"]["bootstrap"]),
        ]
    lineas.append(_fila_bootstrap("Exp. 2 − Exp. 1 (pares comunes, complementario)", c2["bootstrap_v2_menos_v1"]))
    return "\n".join(lineas)


def _tabla_universo(c2):
    lineas = ["| Origen | Pares exp. 1 | Pares exp. 2 | Comunes | Empresas solo en exp. 1 | Empresas solo en exp. 2 |",
              "|---|---:|---:|---:|---|---|"]
    for etiqueta in ORIGENES:
        u = c2["universo_pares"][etiqueta]
        lineas.append(f"| {etiqueta} | {u['n_v1']} | {u['n_v2']} | {u['n_comunes']} | "
                      f"{', '.join(u['empresas_solo_v1']) or '—'} | {', '.join(u['empresas_solo_v2']) or '—'} |")
    return "\n".join(lineas)


def _tabla_cierres(cierres):
    lineas = ["| Empresa | Sector | Empieza el año fiscal en | Cierre inferido | Votos por año | Apoyo | ¿Confiable? |",
              "|---|---|---|---|---|---:|---|"]
    for c in cierres:
        if c["trimestre_reinicio"]:
            inicio = f"T{c['trimestre_reinicio']}"
            cierre = MESES.get(c["mes_cierre"], "—")
        else:
            inicio, cierre = "—", "sin votos"
        votos = " ".join(f"{g[2:]}:T{q}" for g, q in c["votos"].items()) or "—"
        lineas.append(f"| {c['empresa']} | {c['sector']} | {inicio} | {cierre} | {votos} | "
                      f"{_pct(c['apoyo']) if c['n_votos'] else '—'} | {_si_no(c['confiable'])} |")
    return "\n".join(lineas)


def _resumen_cierres(cierres_por_origen):
    lineas = ["| Origen | Empresas | Cierre confiable | Dic. (T1) | Mar. (T2) | Jun. (T3) | Sep. (T4) | Dudoso |",
              "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for etiqueta in ORIGENES:
        cierres = cierres_por_origen[etiqueta]
        confiables = [c for c in cierres if c["confiable"]]
        por_q = {q: sum(c["trimestre_reinicio"] == q for c in confiables) for q in (1, 2, 3, 4)}
        lineas.append(f"| {etiqueta} | {len(cierres)} | {len(confiables)} | {por_q[1]} | {por_q[2]} | {por_q[3]} "
                      f"| {por_q[4]} | {len(cierres) - len(confiables)} |")
    return "\n".join(lineas)


def _tabla_esquemas(verificacion):
    lineas = ["| Cociente | Transición | Pares | Mediana \\|Δ\\| | Percentil 90 | Saltos > 5 pp |",
              "|---|---|---:|---:|---:|---:|"]
    nombres = {"deuda_bancaria": "Deudas bancarias (CP+LP) / activo", "disponibilidades": "Disponibilidades / activo"}
    for clave, nombre in nombres.items():
        for tramo, texto in (("transicion_2024_t1", "2023-T4 → 2024-T1 (5 → 7 dígitos)"),
                             ("otras_t4_t1", "Otros T4 → T1 (mismo esquema)")):
            e = verificacion[clave][tramo]
            lineas.append(f"| {nombre} | {texto} | {e['n']} | {_f(e['mediana'])} | {_f(e['p90'])} | "
                          f"{_pct(e['proporcion_mayor_5pp'])} |")
    return "\n".join(lineas)


def _tabla_seleccion(bloque):
    lineas = ["| Configuración | Puntaje validación (MAE variación) | Épocas por semilla | Elegida |",
              "|---|---:|---|---|"]
    for c in bloque["seleccion"]:
        elegida = "**sí**" if c["nombre"] == bloque["elegido"] else ""
        lineas.append(f"| {c['nombre']} | {_f(c['puntaje_validacion'])} | {c['epocas_por_semilla']} | {elegida} |")
    return "\n".join(lineas)


def _tabla_variacion(bloque):
    lineas = ["| h | Modelo | Activo | Pasivo | Patrimonio | Promedio | n (act/pas/pat) |",
              "|---|---|---:|---:|---:|---:|---|"]
    for h in range(1, HORIZONTE + 1):
        for modelo, por_h in bloque["metricas"].items():
            celdas = por_h[str(h)]
            if all(celdas[v]["n_variacion"] == 0 for v in datos.VARIABLES):
                continue
            valores = [celdas[v]["mae_variacion"] for v in datos.VARIABLES]
            n = "/".join(str(celdas[v]["n_variacion"]) for v in datos.VARIABLES)
            lineas.append(f"| {h} | {NOMBRES_MODELO[modelo]} | " + " | ".join(_f(x) for x in valores)
                          + f" | {_f(float(np.mean(valores)))} | {n} |")
    return "\n".join(lineas)


def _celda_cobertura(resumen, h, variable):
    celda = resumen["por_horizonte_variable"].get(str(h), {}).get(variable)
    return "—" if not celda or not celda["n"] else f"{_pct(celda['cobertura'])} ({celda['n']})"


def _tabla_cobertura_hv(conformal):
    lineas = ["| h | Variable | Exp. 2 conformal | Exp. 2 original | Exp. 1 conformal | Exp. 1 original |",
              "|---|---|---:|---:|---:|---:|"]
    for h in range(1, HORIZONTE + 1):
        for variable in datos.VARIABLES:
            lineas.append(
                f"| {h} | {variable} | "
                + " | ".join(_celda_cobertura(conformal[exp][clave], h, variable)
                             for exp in ("v2", "v1") for clave in ("cobertura_conformal", "cobertura_original"))
                + " |"
            )
    return "\n".join(lineas)


def _tabla_cobertura_global(conformal):
    def celda(resumen):
        return f"{_pct(resumen['cobertura'])} ({resumen['n']})"

    lineas = ["| Ámbito | Exp. 2 conformal | Exp. 2 original | Exp. 1 conformal | Exp. 1 original |",
              "|---|---:|---:|---:|---:|"]
    claves = [(exp, c) for exp in ("v2", "v1") for c in ("cobertura_conformal", "cobertura_original")]
    for etiqueta in ORIGENES:
        lineas.append(f"| Origen {etiqueta} | "
                      + " | ".join(celda(conformal[e][c]["por_origen_global"][etiqueta]) for e, c in claves) + " |")
    for variable in datos.VARIABLES:
        lineas.append(f"| Variable {variable} | "
                      + " | ".join(celda(conformal[e][c]["por_variable"][variable]) for e, c in claves) + " |")
    lineas.append("| **Global** | " + " | ".join(f"**{celda(conformal[e][c]['global'])}**" for e, c in claves) + " |")
    return "\n".join(lineas)


def _tabla_bandas(bandas):
    lineas = ["| h | Variable | Inferior (log) | Superior (log) | Ancho en % del nivel predicho | Residuos | Orígenes |",
              "|---|---|---:|---:|---|---:|---|"]
    for h in range(1, HORIZONTE + 1):
        for variable in datos.VARIABLES:
            b = bandas[str(h)][variable]
            bajo, alto = b["acumulado"]
            ancho = "—" if bajo is None or alto is None else f"{100 * (np.exp(bajo) - 1):+.1f} % a {100 * (np.exp(alto) - 1):+.1f} %"
            lineas.append(f"| {h} | {variable} | {_f(bajo)} | {_f(alto)} | {ancho} | {b['n']} | "
                          f"{b['origenes'][0]}..{b['origenes'][-1]} |")
    return "\n".join(lineas)


# ---------------------------------------------------------------------------
# Informe
# ---------------------------------------------------------------------------

def escribir_informe_v2(ruta, m, config, graficos, duracion):
    c1 = m["criterio_1"]["veredicto"]
    c2 = m["criterio_2"]
    v2 = c2["propio"]["v2"]
    ver2 = v2["veredicto"]
    boot = v2["bootstrap"]
    d1 = c1["detalle"][ORIGEN_PRINCIPAL]
    d2 = ver2["detalle"][ORIGEN_PRINCIPAL]
    v2_v1 = c2["bootstrap_v2_menos_v1"]
    conf = m["conformal"]
    principal = m["origenes"][ORIGEN_PRINCIPAL]
    elegido = config["hiperparametros"]
    reproduce = m["reproduccion_v1"]["reproduce"]

    texto_c1 = "también cumple" if c1["cumple"] else "NO cumple"
    if ver2["cumple"]:
        primera = (f"**Criterio 2 (veredicto oficial): la red v2 SÍ cumple. Criterio 1: la red v2 {texto_c1}"
                   + ("" if c1["cumple"] else f" (mejora en h = 1 solo en {c1['robustez_ganados']} de 3 orígenes de robustez)")
                   + ".**")
        if c2["propio"]["v1"]["veredicto"]["cumple"] and v2_v1["ic_superior"] >= 0:
            primera += ("\n\n**Pero la red v1, sin las features nuevas, también cumple el criterio 2 con el mismo margen: "
                        "la mejora frente a las referencias viene de la red y de medir en h = 1..4, no de las features nuevas.**")
    else:
        motivos = []
        if not ver2["gana_principal"]:
            motivos.append("no mejora a la mejor referencia en el origen principal")
        if ver2["robustez_ganados"] < 2:
            motivos.append(f"mejora solo en {ver2['robustez_ganados']} de 3 orígenes de robustez")
        if not ver2["significativo"]:
            motivos.append("la mejora no es estadísticamente significativa (el IC 95 % no queda debajo de 0)")
        primera = (f"**La red v2 NO cumple el criterio 2 (veredicto oficial): {'; '.join(motivos)}. "
                   f"Criterio 1: {texto_c1}.**")
    if v2_v1["ic_superior"] < 0:
        frase_v1 = (f"La red v2 mejora a la red v1 de forma significativa sobre los pares comunes "
                    f"(diferencia {_signo(v2_v1['diferencia'])}, IC 95 % [{_signo(v2_v1['ic_inferior'])}, "
                    f"{_signo(v2_v1['ic_superior'])}]).")
    else:
        frase_v1 = (f"Frente a la red v1, la diferencia sobre los pares comunes es {_signo(v2_v1['diferencia'])} "
                    f"(IC 95 % [{_signo(v2_v1['ic_inferior'])}, {_signo(v2_v1['ic_superior'])}]): "
                    f"**no hay evidencia de que las features nuevas mejoren a la red**.")

    cierres_principal = m["cierres_por_origen"][ORIGEN_PRINCIPAL]
    n_conf = sum(c["confiable"] for c in cierres_principal)
    cob_v2, cob_v1 = conf["v2"], conf["v1"]
    esquemas = m["verificacion_esquemas"]
    deuda_t, deuda_o = esquemas["deuda_bancaria"]["transicion_2024_t1"], esquemas["deuda_bancaria"]["otras_t4_t1"]
    disp_t, disp_o = esquemas["disponibilidades"]["transicion_2024_t1"], esquemas["disponibilidades"]["otras_t4_t1"]
    resumen = m["datos"]
    canales = "\n".join(f"  - `{c}`: {NOMBRES_CANAL[c]}." for c in resumen["canales_usados"])
    mismos_pares = all(u["n_comunes"] == u["n_v1"] == u["n_v2"] for u in c2["universo_pares"].values())
    if mismos_pares:
        bloque_interseccion = ("**Intersección de pares:** las features nuevas no cambiaron el universo: los dos "
                               "experimentos se evalúan sobre exactamente los mismos pares en los 4 orígenes, así "
                               "que la evaluación sobre la intersección coincide con la de pares propios.")
        bloque_interseccion_h1 = "Los pares son los mismos en los dos experimentos (ver 6.1)."
    else:
        bloque_interseccion = ("**Intersección de pares** (exactamente los mismos pares para los dos experimentos y "
                               "las referencias):\n\n"
                               + _tabla_criterio(c2["interseccion"]["v1"], c2["interseccion"]["v2"], "comunes"))
        bloque_interseccion_h1 = ("Intersección:\n\n"
                                  + _tabla_h1(c2["mae_h1"]["interseccion"]["v1"], c2["mae_h1"]["interseccion"]["v2"]))
    elegidos_sin_cal = [e for e in ORIGENES if m["origenes"][e]["elegido"].endswith("_sincal")]

    texto = f"""# Informe de la red neuronal de proyección — experimento 2

## 1. Veredictos

{primera}

- **Criterio 2** (`docs/ml/criterio_aceptacion_v2.md`, fijado después de conocer el experimento 1 y antes de entrenar la red v2): MAE de la variación logarítmica, promedio de las 3 variables y de los horizontes 1..3 (2025-T4) o 1..4 (robustez), frente a la mejor referencia de cada origen.
  - Origen principal 2025-T4: red v2 {_f(d2['mae_red'], 5)} vs. {NOMBRES_MODELO[d2['mejor_referencia']]} {_f(d2['mae_mejor_referencia'], 5)} → {'mejora' if d2['mejora'] else 'no mejora'}.
  - Robustez: mejora en {ver2['robustez_ganados']} de {ver2['robustez_total']} orígenes.
  - Bootstrap pareado por empresa (10.000 réplicas, semilla {boot['semilla']}): diferencia MAE(red v2) − MAE(mejor referencia) = {_signo(boot['diferencia'])}, IC 95 % [{_signo(boot['ic_inferior'])}, {_signo(boot['ic_superior'])}] → {'significativa' if ver2['significativo'] else 'no significativa'}.
  - **Veredicto criterio 2: {'CUMPLE' if ver2['cumple'] else 'NO CUMPLE'}.**
- **Criterio 1** (`docs/ml/criterio_aceptacion.md`, MAE de la variación en h = 1): principal 2025-T4 red v2 {_f(d1['mae_red'], 5)} vs. {NOMBRES_MODELO[d1['mejor_referencia']]} {_f(d1['mae_mejor_referencia'], 5)} → {'mejora' if d1['mejora'] else 'no mejora'}; robustez {c1['robustez_ganados']} de {c1['robustez_total']}. **Veredicto criterio 1: {'CUMPLE' if c1['cumple'] else 'NO CUMPLE'}.**
- **Experimento 1 con el criterio 2 (solo comparación):** {'cumpliría' if c2['propio']['v1']['veredicto']['cumple'] else 'tampoco cumple'} (principal: {'mejora' if c2['propio']['v1']['veredicto']['gana_principal'] else 'no mejora'}; robustez {c2['propio']['v1']['veredicto']['robustez_ganados']} de 3; IC 95 % [{_signo(c2['propio']['v1']['bootstrap']['ic_inferior'])}, {_signo(c2['propio']['v1']['bootstrap']['ic_superior'])}]). Su veredicto oficial sigue siendo el del criterio 1 (no cumple).
- **Red v2 vs. red v1:** {frase_v1}
- **Modelo elegido** (validación interna del origen 2025-T4): `{principal['elegido']}`, ensamble de {len(config['semillas'])} semillas.
- **Bandas conformal:** cobertura real en la prueba {_pct(cob_v2['cobertura_conformal']['global']['cobertura'])} (red v2) y {_pct(cob_v1['cobertura_conformal']['global']['cobertura'])} (red v1), contra {_pct(cob_v1['cobertura_original']['global']['cobertura'])} de las bandas originales del experimento 1 (objetivo 80 %).
- **Reproducción del experimento 1:** el código actual reproduce {'exactamente' if reproduce else 'NO exactamente'} las métricas guardadas en `backend/ml_models/proyeccion/v1/metricas.json` (mismas métricas y mismo modelo elegido en los 4 orígenes).

## 2. Qué cambió respecto del experimento 1

Se mantuvo todo el protocolo: universo (sin BIT ni CJN; AGU y MSC solo entrenan), búsqueda de 8 configuraciones MLP/GRU con ventanas de 4 y 6, ensamble de 3 semillas fijas, selección por validación interna O−4→O, reentrenamiento con todo ≤ O, pronóstico directo h = 1..4, las 3 referencias y los mismos orígenes. Cambian las entradas:

- **Canales nuevos** (rezagos por trimestre, junto a las 3 variaciones):
{canales}
- **Estáticos nuevos:** posición dentro del año fiscal del primer trimestre pronosticado (one-hot de 4; con cierre dudoso, el trimestre calendario) y la marca `inferencia_dudosa`.
- **Trimestre calendario:** se mantiene en las 8 configuraciones de la búsqueda y, además, se prueba la mejor de ellas **sin** trimestre calendario (9.º candidato); queda la que tenga menor puntaje de validación interna. Se eligió la variante sin calendario en: {', '.join(elegidos_sin_cal) or 'ningún origen'}.
- **Descartadas:** deudas bancarias (CP + LP) / activo, porque el mapeo entre esquemas de códigos no es robusto (sección 5). No se integró el Estado de Resultados.
- **Sin fuga:** para cada origen O, el cierre fiscal, la desacumulación y todos los canales se calculan con datos ≤ O; el escalado (también el de los canales) se ajusta solo con las ventanas de entrenamiento; las bandas conformal de O se calibran solo con backtests de orígenes ≤ O−4.
- **Universo:** una ventana v2 exige que existan sus canales. Si eso deja afuera un par (empresa, trimestre, variable), sale también para las referencias de ese experimento; por eso los dos experimentos se comparan además sobre la **intersección** de pares (sección 6).

## 3. Datos

- Snapshot v2: `{resumen['ruta_snapshot']}`, SHA-256 `{resumen['hash']}`. Mismos totales que el snapshot del experimento 1 (SHA-256 `{m['snapshot_v1_sha256']}`), más las cuentas puntuales mapeadas.
- Reportes: {resumen['reportes_snapshot']} en el snapshot, {resumen['reportes_universo']} en el universo ({resumen['n_empresas']} empresas). Esquemas de códigos en el universo: {', '.join(f'{k} dígitos: {v}' for k, v in resumen['reportes_por_esquema'].items())}.
- Mapeo por código **y** nombre normalizado: Resultados de la Gestión 39000 ↔ 3090000; Disponibilidades 11100 ↔ 1010000; Deudas bancarias CP 21200 ↔ 2020000 y LP 22200 ↔ 2100000. Verificado en la BD: cada código lleva siempre el mismo nombre (salvo una errata de origen, "Finanieras", en 2 reportes). Si la cuenta no figura y las cuentas listadas suman los totales, vale 0; si no suman, queda sin dato.
- Reportes con cuentas que no suman los totales: {', '.join(resumen['reportes_incompletos']) or 'ninguno'}. El esquema de 4 dígitos (MSC 2025-T2, plan del sector público) no tiene equivalencia y queda sin dato.
- Cobertura en el universo: Resultados de la Gestión sin dato en {resumen['cobertura_cuentas']['resultados_gestion']['sin_dato']} reportes; disponibilidades sin dato en {resumen['cobertura_cuentas']['disponibilidades']['sin_dato']}.

## 4. Cierres fiscales inferidos

"Resultados de la Gestión" es acumulado desde el inicio del año fiscal. El cierre **no se asume** por tipo de empresa: se infiere del trimestre en que el acumulado se reinicia.

- **Estadístico de reinicio** del trimestre t: s_t = |A_t| − |A_t − A_{{t−1}}|. Si en t empieza el año fiscal, A_t es la utilidad de un solo trimestre y la caída respecto de A_{{t−1}} es grande (s_t < 0); si no, A_t arrastra los trimestres previos (s_t > 0).
- **Voto anual:** en cada año calendario con sus 4 transiciones observadas (T4 previo → T1, …, T3 → T4) vota el trimestre de menor s_t, si es negativo.
- **Regla de confianza** (fijada antes de entrenar): cierre **confiable** si hay al menos 2 votos y el trimestre más votado reúne al menos 2/3. Si no, **dudoso**: se usa el acumulado sobre patrimonio y su cambio, con la marca `inferencia_dudosa` = 1.
- Para cada origen O solo se usan datos ≤ O.
- Con cierre confiable se desacumula: en el trimestre de reinicio la utilidad es el acumulado; en los demás, A_t − A_{{t−1}} (si falta A_{{t−1}}, no hay dato y la ventana no se arma).

Resumen por origen de prueba:

{_resumen_cierres(m['cierres_por_origen'])}

Tabla de cierres inferidos con datos ≤ 2025-T4 ({n_conf} de {len(cierres_principal)} confiables). "Votos por año": año (2 dígitos) y trimestre en que se reinició el acumulado.

{_tabla_cierres(cierres_principal)}

Control de sentido (no se usa para inferir): los cierres confiables son coherentes con los cierres habituales por actividad en Bolivia (diciembre en comercio, servicios, electricidad y transporte; marzo en la industria; junio en la agroindustria), y las petroleras se reparten entre marzo y diciembre. Quedan sin votos o con uno solo, sobre todo, empresas de historia corta (DTC, FAN, FCZ, MDS, MSL, TSM, EMT y MSC tienen datos recién desde 2024–2026) y algunas en las que el acumulado no muestra un reinicio claro (FBF, PIN).

## 5. Deudas bancarias y disponibilidades: ¿el mapeo entre esquemas es robusto?

**Deudas bancarias: NO. Se omiten.** Código y nombre coinciden entre esquemas, pero **el contenido de la cuenta cambia** en el paso de 5 a 7 dígitos (2024-T1):

- En 5 dígitos, algunas empresas registraban en "Deudas Bancarias y Financieras" también sus emisiones de valores. En 7 dígitos esas emisiones tienen cuenta propia (2030000 y 2110000 "Deudas por Emisión de Valores"). Verificado en la BD (`CuentaReporte`, reportes `PROCESADO`):
  - **TDE:** en 2023-T4, deudas bancarias LP 2.746.616 sin cuenta de emisiones; en 2024-T1, deudas bancarias LP 1.500.104 **y** emisiones LP 1.157.280. El cociente deuda bancaria / activo cae de 0,385 a 0,216 sin un hecho económico detrás.
  - **NIB:** 485.378 en 2023-T4 (sin emisiones) → 364.345 de deuda bancaria y 74.004 de emisiones en 2024-T1.
  - **EPE y FBF:** aparece una cuenta de emisiones en 2024-T1 que no existía en 2023-T4, y la deuda bancaria salta (EPE: 11.017 → 0; FBF: 0 → 456.699).
  - En total, 4 de las 38 empresas con ambos trimestres cambian la clasificación justo en el cambio de esquema; otras 27 ya separaban las emisiones en 5 dígitos (21300 y 22300).
- Con los datos del snapshot (cambio absoluto trimestral del cociente):

{_tabla_esquemas(esquemas)}

  En la transición de esquema, la mediana del salto de la deuda bancaria es {_f(deuda_t['mediana'])} contra {_f(deuda_o['mediana'])} en los demás T4 → T1, y los saltos de más de 5 puntos del activo pasan de {_pct(deuda_o['proporcion_mayor_5pp'])} a {_pct(deuda_t['proporcion_mayor_5pp'])}. Una red entrenada con 2013–2023 vería un quiebre artificial justo antes de los orígenes 2024-T4 y 2025-T4.
- Alternativa no usada (fuera del pedido): sumar deudas bancarias y emisiones de valores en ambos esquemas daría una "deuda financiera" comparable, pero no es la variable pedida.

**Disponibilidades: SÍ. Se usan** (disponibilidades / activo). 11100 y 1010000 se llaman igual en todos los reportes y la transición de esquema no salta más que un T4 → T1 cualquiera (mediana {_f(disp_t['mediana'])} contra {_f(disp_o['mediana'])}; saltos > 5 pp {_pct(disp_t['proporcion_mayor_5pp'])} contra {_pct(disp_o['proporcion_mayor_5pp'])}).

## 6. Resultados

### 6.1 Experimento 1 vs. experimento 2 vs. referencias — métrica del criterio 2

MAE de la variación logarítmica, promedio de 3 variables y horizontes 1..3 (2025-T4) o 1..4. Referencias calculadas sobre los pares del experimento 2.

**Pares propios de cada experimento** (veredicto oficial del criterio 2 para v2):

{_tabla_criterio(c2['propio']['v1'], v2, 'exp. 2')}

{bloque_interseccion}

Universo de pares por origen:

{_tabla_universo(c2)}

### 6.2 Horizonte 1 (métrica del criterio 1)

Pares propios:

{_tabla_h1(c2['mae_h1']['propio']['v1'], c2['mae_h1']['propio']['v2'])}

{bloque_interseccion_h1}

### 6.3 Bootstrap pareado por empresa

10.000 réplicas, semilla {boot['semilla']}. Se remuestrean empresas con reposición; cada una arrastra todos sus pares (empresa, trimestre, variable) de los 4 orígenes. En cada réplica se recalcula la diferencia de MAE sobre el conjunto agregado de pares, con la mejor referencia de cada origen fija. IC 95 % por percentiles 2,5 y 97,5. "Diferencia (punto)" es la de la muestra original; "media de réplicas", el promedio de las 10.000 diferencias.

{_tabla_bootstrap(c2, con_interseccion=not mismos_pares)}

La última fila no es parte de ningún criterio: responde si las features nuevas mejoran a la red v1 sobre los mismos pares.

**Lectura:** la red (v1 o v2) mejora a la naive en {_pct(-boot['diferencia'] / boot['mae_referencia'])} del MAE agregado ({_f(boot['mae_red'], 5)} contra {_f(boot['mae_referencia'], 5)}), y esa mejora es significativa con esta prueba. La ventaja aparece sobre todo en h = 2..4: en h = 1 la red pierde contra la naive en 2 de los 3 orígenes de robustez (sección 6.2). Las features nuevas no agregan nada medible: la diferencia entre v2 y v1 es {_signo(v2_v1['diferencia'])} con IC 95 % [{_signo(v2_v1['ic_inferior'])}, {_signo(v2_v1['ic_superior'])}].

### 6.4 Selección por origen (validación interna, red v2)
"""
    for etiqueta in ORIGENES:
        texto += f"\n**Origen {etiqueta}**\n\n{_tabla_seleccion(m['origenes'][etiqueta])}\n"

    texto += "\n### 6.5 Red v2 vs. referencias por horizonte y variable (MAE de la variación)\n"
    for etiqueta in ORIGENES:
        bloque = m["origenes"][etiqueta]
        nota = " Para 2026-T4 no hay datos publicados: el horizonte 4 no se evalúa." if etiqueta == ORIGEN_PRINCIPAL else ""
        texto += (f"\n#### Origen {_origen(etiqueta)}\n\nEmpresas con pronóstico de la red v2: "
                  f"{len(bloque['empresas_evaluadas'])}.{nota}\n\n{_tabla_variacion(bloque)}\n")

    texto += f"""
## 7. Bandas conformal

### 7.1 Método

Las bandas del experimento 1 salían de los cuantiles 10/90 % de los residuos de **una sola** validación interna (un año), y cubrieron menos de lo prometido. Ahora se usa **split conformal rolling**, por horizonte h y variable:

1. Se corre el backtesting completo (mismo protocolo: selección, reentrenamiento, pronóstico) en los cierres de año 2018-T4 a 2025-T4.
2. Residuo de cada par con origen C: r = log(x_{{C+h}} / x_C) − suma de las variaciones predichas 1..h. Es el error del **nivel** en escala logarítmica, así que el nivel real cae en la banda [x̂·e^lo, x̂·e^hi] si y solo si lo ≤ r ≤ hi.
3. Para un origen de prueba O se juntan los residuos de los orígenes C ≤ O−4 (cuyo horizonte 4 ya se conocía en O): 2018–2021 para 2022-T4, …, 2018–2024 para 2025-T4. **Nunca** residuos de O ni posteriores.
4. Con n residuos y α = 0,2: lo = k_inf-ésimo menor, k_inf = ⌊(n+1)·0,1⌋; hi = k_sup-ésimo menor, k_sup = ⌈(n+1)·0,9⌉ (corrección de muestra finita). Si los residuos fueran intercambiables, cada cola fallaría con probabilidad ≤ 10 % y la cobertura sería ≥ 80 %. No lo son del todo (años con shocks distintos), así que la cobertura real se mide en la prueba.

Se aplicó igual a la red v1 (con sus propios backtests) y a la red v2. "Original" es la banda de cada experimento con el método del experimento 1, medida sobre los mismos pares.

### 7.2 Cobertura real en los orígenes de prueba (objetivo 80 %)

Global, por origen y por variable (entre paréntesis, número de pares):

{_tabla_cobertura_global(conf)}

Por horizonte y variable (los 4 orígenes de prueba juntos):

{_tabla_cobertura_hv(conf)}

**Lectura:** las bandas conformal suben la cobertura global de {_pct(cob_v1['cobertura_original']['global']['cobertura'])} a {_pct(cob_v1['cobertura_conformal']['global']['cobertura'])} (red v1) y de {_pct(cob_v2['cobertura_original']['global']['cobertura'])} a {_pct(cob_v2['cobertura_conformal']['global']['cobertura'])} (red v2), y quedan cerca del 80 % en 2022-T4, 2023-T4 y 2024-T4. Pero en el origen principal 2025-T4 cubren solo {_pct(cob_v2['cobertura_conformal']['por_origen_global'][ORIGEN_PRINCIPAL]['cobertura'])} (red v2): 2026 tuvo variaciones más grandes que los años de calibración, y una banda calibrada con el pasado no lo anticipa. La mejora es real pero chica; las bandas siguen siendo orientativas.

### 7.3 Bandas del modelo guardado (red v2, origen 2025-T4)

{_tabla_bandas(conf['v2']['bandas'][ORIGEN_PRINCIPAL])}

## 8. Gráficos: red v2 con bandas conformal (origen 2025-T4)

Nivel en millones de Bs. Línea negra: real; azul: red v2 con su banda conformal 80 %; naranja punteada: la mejor referencia del origen principal según el criterio 2 ({NOMBRES_MODELO[d2['mejor_referencia']]}). La línea vertical marca el origen.

"""
    for grafico in graficos:
        texto += f"![{Path(grafico).stem}](img/v2/{Path(grafico).name})\n\n"

    texto += f"""## 9. Limitaciones

- **Criterio 2 fijado después de ver el experimento 1:** se declaró así en el documento del criterio. Agrega horizontes y una prueba de significancia, pero no es ciego al experimento 1, y el experimento 1 ya lo cumple. Por eso el "cumple" de la red v2 no prueba el valor de las features nuevas; solo dice que la red, medida en h = 1..4, supera a la mejor referencia.
- **Muestra chica para la significancia:** el bootstrap remuestrea {boot['n_empresas']} empresas. El IC queda debajo de 0, pero cerca ({_signo(boot['ic_superior'])}); la mejora es chica en términos prácticos y diferencias de milésimas entre v1 y v2 no se distinguen del azar.
- **Inferencia del cierre:** {len(cierres_principal) - n_conf} de {len(cierres_principal)} empresas quedan con cierre dudoso en 2025-T4 (historia corta, años con pérdidas o un posible cambio de cierre, como FIN o PAR). Para ellas la feature es el acumulado, que mezcla trimestres distintos del año fiscal.
- **Utilidad sobre patrimonio:** con patrimonio chico el cociente es extremo (p. ej. EMT); lo contienen el escalado robusto y el recorte a ±5, pero esas observaciones aportan poco.
- **Deudas bancarias omitidas:** el quiebre de clasificación de 2024 impide usarlas sin una variable redefinida (deudas bancarias + emisiones).
- **Bandas conformal:** suponen que los errores de años pasados representan los del año de prueba. Para 2022-T4 se calibran con solo 4 años; un año atípico mueve la cobertura. Son bandas por celda (h, variable), no conjuntas para la trayectoria.
- **Sin Estado de Resultados ni variables macro:** la red no ve ventas, inflación, tipo de cambio ni eventos de las empresas.
- **2026-T4 no publicado:** el origen principal cubre h = 1..3.
- **Modelo guardado:** reentrenado con datos ≤ 2025-T4. Para producción convendría reentrenarlo hasta 2026-T3.

## 10. Reproducción

```
cd backend
venv/Scripts/python.exe -m pip install -r requirements/ml.txt
venv/Scripts/python.exe manage.py entrenar_proyeccion --experimento v2                   # extrae el snapshot v2 de la BD (solo lectura) y corre todo
venv/Scripts/python.exe manage.py entrenar_proyeccion --experimento v2 --desde-snapshot  # usa los snapshots existentes, sin la BD
```

(`--version` lo reserva Django para su propia versión; por eso la opción se llama `--experimento`.) Un solo comando corre los backtests de los dos experimentos en 8 orígenes, verifica que el experimento 1 se reproduzca, evalúa los criterios 1 y 2, calibra las bandas conformal y escribe los artefactos, los gráficos y este informe.

Artefactos en `backend/ml_models/proyeccion/v2/`: `pesos.pt`, `escalador.json`, `config.json` (hash del snapshot, versiones y bandas conformal), `metricas.json` y `predicciones_backtesting.csv`. Los artefactos del experimento 1 (`v1/`) no se tocan. Duración de esta corrida: {duracion / 60:.1f} minutos en CPU.
"""
    Path(ruta).parent.mkdir(parents=True, exist_ok=True)
    Path(ruta).write_text(texto, encoding="utf-8")
    return Path(ruta)
