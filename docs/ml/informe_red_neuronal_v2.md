# Informe de la red neuronal de proyección — experimento 2

## 1. Veredictos

**Criterio 2 (veredicto oficial): la red v2 SÍ cumple. Criterio 1: la red v2 NO cumple (mejora en h = 1 solo en 1 de 3 orígenes de robustez).**

**Pero la red v1, sin las features nuevas, también cumple el criterio 2 con el mismo margen: la mejora frente a las referencias viene de la red y de medir en h = 1..4, no de las features nuevas.**

- **Criterio 2** (`docs/ml/criterio_aceptacion_v2.md`, fijado después de conocer el experimento 1 y antes de entrenar la red v2): MAE de la variación logarítmica, promedio de las 3 variables y de los horizontes 1..3 (2025-T4) o 1..4 (robustez), frente a la mejor referencia de cada origen.
  - Origen principal 2025-T4: red v2 0.07660 vs. Naive 0.08172 → mejora.
  - Robustez: mejora en 3 de 3 orígenes.
  - Bootstrap pareado por empresa (10.000 réplicas, semilla 20261206): diferencia MAE(red v2) − MAE(mejor referencia) = -0.00236, IC 95 % [-0.00375, -0.00105] → significativa.
  - **Veredicto criterio 2: CUMPLE.**
- **Criterio 1** (`docs/ml/criterio_aceptacion.md`, MAE de la variación en h = 1): principal 2025-T4 red v2 0.05101 vs. Naive 0.05278 → mejora; robustez 1 de 3. **Veredicto criterio 1: NO CUMPLE.**
- **Experimento 1 con el criterio 2 (solo comparación):** cumpliría (principal: mejora; robustez 3 de 3; IC 95 % [-0.00387, -0.00099]). Su veredicto oficial sigue siendo el del criterio 1 (no cumple).
- **Red v2 vs. red v1:** Frente a la red v1, la diferencia sobre los pares comunes es +3.5e-07 (IC 95 % [-0.00061, +0.00069]): **no hay evidencia de que las features nuevas mejoren a la red**.
- **Modelo elegido** (validación interna del origen 2025-T4): `mlp_v6_o32`, ensamble de 3 semillas.
- **Bandas conformal:** cobertura real en la prueba 76 % (red v2) y 76 % (red v1), contra 74 % de las bandas originales del experimento 1 (objetivo 80 %).
- **Reproducción del experimento 1:** el código actual reproduce exactamente las métricas guardadas en `backend/ml_models/proyeccion/v1/metricas.json` (mismas métricas y mismo modelo elegido en los 4 orígenes).

## 2. Qué cambió respecto del experimento 1

Se mantuvo todo el protocolo: universo (sin BIT ni CJN; AGU y MSC solo entrenan), búsqueda de 8 configuraciones MLP/GRU con ventanas de 4 y 6, ensamble de 3 semillas fijas, selección por validación interna O−4→O, reentrenamiento con todo ≤ O, pronóstico directo h = 1..4, las 3 referencias y los mismos orígenes. Cambian las entradas:

- **Canales nuevos** (rezagos por trimestre, junto a las 3 variaciones):
  - `rentabilidad`: utilidad del trimestre / patrimonio (cierre confiable) o Resultados de la Gestión acumulado / patrimonio (cierre dudoso).
  - `cambio_resultado`: cambio trimestral de Resultados de la Gestión / patrimonio.
  - `disponibilidades`: disponibilidades / activo.
- **Estáticos nuevos:** posición dentro del año fiscal del primer trimestre pronosticado (one-hot de 4; con cierre dudoso, el trimestre calendario) y la marca `inferencia_dudosa`.
- **Trimestre calendario:** se mantiene en las 8 configuraciones de la búsqueda y, además, se prueba la mejor de ellas **sin** trimestre calendario (9.º candidato); queda la que tenga menor puntaje de validación interna. Se eligió la variante sin calendario en: ningún origen.
- **Descartadas:** deudas bancarias (CP + LP) / activo, porque el mapeo entre esquemas de códigos no es robusto (sección 5). No se integró el Estado de Resultados.
- **Sin fuga:** para cada origen O, el cierre fiscal, la desacumulación y todos los canales se calculan con datos ≤ O; el escalado (también el de los canales) se ajusta solo con las ventanas de entrenamiento; las bandas conformal de O se calibran solo con backtests de orígenes ≤ O−4.
- **Universo:** una ventana v2 exige que existan sus canales. Si eso deja afuera un par (empresa, trimestre, variable), sale también para las referencias de ese experimento; por eso los dos experimentos se comparan además sobre la **intersección** de pares (sección 6).

## 3. Datos

- Snapshot v2: `backend/data/proyeccion/snapshot_cuentas_v2.csv`, SHA-256 `955afa187ca4335d064c6e3aa148d60965aae1242c9a0c74278e92f312357ee8`. Mismos totales que el snapshot del experimento 1 (SHA-256 `2c5b40491d279aa500739cdec9734950eaf512ed041e19db3008a6ec3d6c2433`), más las cuentas puntuales mapeadas.
- Reportes: 2013 en el snapshot, 1970 en el universo (52 empresas). Esquemas de códigos en el universo: 4 dígitos: 1, 5 dígitos: 1461, 7 dígitos: 508.
- Mapeo por código **y** nombre normalizado: Resultados de la Gestión 39000 ↔ 3090000; Disponibilidades 11100 ↔ 1010000; Deudas bancarias CP 21200 ↔ 2020000 y LP 22200 ↔ 2100000. Verificado en la BD: cada código lleva siempre el mismo nombre (salvo una errata de origen, "Finanieras", en 2 reportes). Si la cuenta no figura y las cuentas listadas suman los totales, vale 0; si no suman, queda sin dato.
- Reportes con cuentas que no suman los totales: BPC 2016-T2 (esquema 5), GYE 2015-T2 (esquema 5), GYE 2015-T4 (esquema 5), GYE 2017-T2 (esquema 5), MSC 2025-T2 (esquema 4). El esquema de 4 dígitos (MSC 2025-T2, plan del sector público) no tiene equivalencia y queda sin dato.
- Cobertura en el universo: Resultados de la Gestión sin dato en 1 reportes; disponibilidades sin dato en 1.

## 4. Cierres fiscales inferidos

"Resultados de la Gestión" es acumulado desde el inicio del año fiscal. El cierre **no se asume** por tipo de empresa: se infiere del trimestre en que el acumulado se reinicia.

- **Estadístico de reinicio** del trimestre t: s_t = |A_t| − |A_t − A_{t−1}|. Si en t empieza el año fiscal, A_t es la utilidad de un solo trimestre y la caída respecto de A_{t−1} es grande (s_t < 0); si no, A_t arrastra los trimestres previos (s_t > 0).
- **Voto anual:** en cada año calendario con sus 4 transiciones observadas (T4 previo → T1, …, T3 → T4) vota el trimestre de menor s_t, si es negativo.
- **Regla de confianza** (fijada antes de entrenar): cierre **confiable** si hay al menos 2 votos y el trimestre más votado reúne al menos 2/3. Si no, **dudoso**: se usa el acumulado sobre patrimonio y su cambio, con la marca `inferencia_dudosa` = 1.
- Para cada origen O solo se usan datos ≤ O.
- Con cierre confiable se desacumula: en el trimestre de reinicio la utilidad es el acumulado; en los demás, A_t − A_{t−1} (si falta A_{t−1}, no hay dato y la ventana no se arma).

Resumen por origen de prueba:

| Origen | Empresas | Cierre confiable | Dic. (T1) | Mar. (T2) | Jun. (T3) | Sep. (T4) | Dudoso |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2025-T4 | 52 | 34 | 23 | 8 | 3 | 0 | 18 |
| 2022-T4 | 52 | 29 | 19 | 7 | 3 | 0 | 23 |
| 2023-T4 | 52 | 31 | 20 | 8 | 3 | 0 | 21 |
| 2024-T4 | 52 | 34 | 22 | 9 | 3 | 0 | 18 |

Tabla de cierres inferidos con datos ≤ 2025-T4 (34 de 52 confiables). "Votos por año": año (2 dígitos) y trimestre en que se reinició el acumulado.

| Empresa | Sector | Empieza el año fiscal en | Cierre inferido | Votos por año | Apoyo | ¿Confiable? |
|---|---|---|---|---|---:|---|
| AGU | Industrial | T2 | marzo | 14:T2 15:T2 16:T1 17:T2 18:T2 19:T2 20:T2 21:T2 | 88 % | Sí |
| BPC | Eléctricas | T1 | diciembre | 14:T1 15:T3 16:T4 17:T1 19:T1 20:T1 21:T1 22:T1 23:T1 | 78 % | Sí |
| CMI | Comercio | T1 | diciembre | 20:T1 21:T1 22:T1 23:T1 25:T1 | 100 % | Sí |
| COR | Eléctricas | T1 | diciembre | 14:T1 15:T1 16:T1 17:T1 18:T1 19:T1 20:T1 21:T1 22:T1 23:T1 25:T1 | 100 % | Sí |
| CTM | Servicios | T1 | diciembre | 23:T1 24:T1 25:T1 | 100 % | Sí |
| DIN | Industrial | T2 | marzo | 14:T2 15:T2 16:T2 17:T2 18:T2 19:T4 21:T2 22:T2 23:T2 24:T2 25:T2 | 91 % | Sí |
| DMT | Comercio | T1 | diciembre | 20:T1 22:T1 23:T1 24:T1 25:T1 | 100 % | Sí |
| DTC | Comercio | — | sin votos | — | — | No |
| EEO | Eléctricas | T1 | diciembre | 14:T1 15:T1 16:T1 17:T1 18:T1 19:T1 20:T1 21:T1 22:T1 23:T1 24:T1 25:T1 | 100 % | Sí |
| EFO | Transporte | T1 | diciembre | 14:T1 15:T1 16:T1 17:T1 18:T1 19:T1 20:T4 21:T1 24:T1 25:T4 | 80 % | Sí |
| ELF | Eléctricas | T1 | diciembre | 14:T1 15:T1 16:T1 17:T1 18:T1 19:T1 20:T1 21:T1 22:T1 23:T1 24:T1 25:T1 | 100 % | Sí |
| ELP | Eléctricas | T1 | diciembre | 14:T1 15:T1 16:T1 17:T1 18:T1 19:T1 20:T1 21:T1 22:T1 23:T1 24:T1 25:T1 | 100 % | Sí |
| EMT | Minero | T4 | septiembre | 25:T4 | 100 % | No |
| EPA | Petroleras | T2 | marzo | 14:T2 15:T2 16:T2 17:T2 18:T1 19:T1 20:T1 22:T2 23:T2 25:T2 | 70 % | Sí |
| EPE | Petroleras | T1 | diciembre | 16:T1 17:T4 18:T1 19:T1 20:T1 22:T1 24:T3 25:T1 | 75 % | Sí |
| FAN | Industrial | — | sin votos | — | — | No |
| FBF | Comercio | — | sin votos | — | — | No |
| FCA | Transporte | T1 | diciembre | 16:T4 17:T4 18:T1 19:T4 20:T1 21:T1 22:T2 23:T4 24:T2 25:T1 | 40 % | No |
| FCZ | Comercio | — | sin votos | — | — | No |
| FIN | Industrial | T2 | marzo | 14:T3 15:T3 16:T2 17:T3 18:T3 19:T2 20:T4 21:T2 22:T2 23:T2 25:T2 | 55 % | No |
| GNI | Servicios | T1 | diciembre | 20:T1 21:T1 22:T3 23:T2 24:T4 25:T1 | 50 % | No |
| GRB | Agroindustrial | T3 | junio | 15:T3 16:T2 17:T3 18:T3 25:T3 | 80 % | Sí |
| GUA | Eléctricas | T1 | diciembre | 14:T1 15:T1 16:T3 17:T1 19:T1 20:T4 21:T1 22:T1 23:T1 24:T1 25:T1 | 82 % | Sí |
| GYE | Eléctricas | T1 | diciembre | 15:T1 16:T1 17:T1 18:T1 19:T1 20:T1 22:T1 23:T1 25:T1 | 100 % | Sí |
| HLT | Servicios | T1 | diciembre | 14:T1 15:T1 16:T1 17:T1 18:T1 19:T1 21:T1 22:T1 23:T1 24:T4 25:T1 | 91 % | Sí |
| ICT | Construcción | T2 | marzo | 21:T2 22:T2 23:T1 24:T2 25:T3 | 60 % | No |
| IEL | Comercio | T1 | diciembre | 21:T1 23:T1 | 100 % | Sí |
| IOL | Industrial | T2 | marzo | 14:T4 15:T2 16:T2 17:T2 18:T1 19:T2 20:T2 23:T3 25:T4 | 56 % | No |
| ITA | Industrial | T2 | marzo | 21:T2 22:T2 23:T2 24:T2 25:T1 | 80 % | Sí |
| JSF | Comercio | T1 | diciembre | 21:T1 23:T1 25:T1 | 100 % | Sí |
| MDS | Comercio | T1 | diciembre | 25:T1 | 100 % | No |
| MSC | Municipios | — | sin votos | — | — | No |
| MSL | Minero | — | sin votos | — | — | No |
| NIB | Comercio | T1 | diciembre | 20:T1 22:T1 23:T1 24:T1 25:T1 | 100 % | Sí |
| NUT | Agroindustrial | T3 | junio | 14:T1 15:T2 16:T3 17:T3 18:T4 19:T3 20:T3 22:T1 23:T3 24:T3 25:T3 | 64 % | No |
| NXS | Comercio | T1 | diciembre | 24:T1 25:T1 | 100 % | Sí |
| PAR | Servicios | T1 | diciembre | 17:T3 18:T3 19:T3 20:T1 21:T1 22:T1 23:T4 24:T4 25:T4 | 33 % | No |
| PCH | Petroleras | T2 | marzo | 14:T2 15:T2 17:T2 18:T1 19:T1 20:T3 21:T2 22:T2 23:T2 24:T2 25:T2 | 73 % | Sí |
| PIN | Servicios | T1 | diciembre | 22:T1 | 100 % | No |
| PLR | Industrial | T2 | marzo | 14:T2 15:T2 16:T2 17:T2 20:T2 25:T3 | 83 % | Sí |
| POL | Agroindustrial | T3 | junio | 16:T2 17:T3 18:T3 19:T3 20:T3 22:T3 23:T3 24:T3 25:T3 | 89 % | Sí |
| PTF | Industrial | T2 | marzo | 22:T2 24:T2 25:T2 | 100 % | Sí |
| SBC | Industrial | T2 | marzo | 14:T2 15:T2 16:T2 17:T2 18:T2 19:T2 21:T2 23:T2 24:T1 25:T1 | 80 % | Sí |
| SOF | Agroindustrial | T3 | junio | 15:T3 16:T3 18:T3 19:T3 20:T3 21:T3 23:T2 24:T3 | 88 % | Sí |
| TAE | Comercio | T1 | diciembre | 22:T1 23:T4 24:T1 25:T1 | 75 % | Sí |
| TCB | Servicios | T1 | diciembre | 14:T1 17:T1 18:T1 20:T1 21:T4 | 80 % | Sí |
| TDE | Eléctricas | T1 | diciembre | 14:T1 15:T1 16:T1 17:T1 18:T1 19:T1 20:T1 21:T1 22:T1 23:T1 24:T1 25:T1 | 100 % | Sí |
| TRD | Petroleras | T1 | diciembre | 14:T1 15:T1 16:T1 17:T1 18:T1 19:T1 20:T1 21:T1 22:T1 23:T1 24:T1 25:T1 | 100 % | Sí |
| TSM | Industrial | — | sin votos | — | — | No |
| TYS | Servicios | T1 | diciembre | 14:T1 15:T1 16:T1 17:T1 19:T1 20:T2 21:T1 24:T1 25:T1 | 89 % | Sí |
| VAH | Eléctricas | T1 | diciembre | 17:T1 18:T1 19:T4 20:T1 22:T4 23:T4 25:T1 | 57 % | No |
| VID | Servicios | T1 | diciembre | 14:T1 15:T1 16:T1 17:T1 18:T1 19:T1 20:T1 21:T1 22:T4 23:T1 24:T1 25:T1 | 92 % | Sí |

Control de sentido (no se usa para inferir): los cierres confiables son coherentes con los cierres habituales por actividad en Bolivia (diciembre en comercio, servicios, electricidad y transporte; marzo en la industria; junio en la agroindustria), y las petroleras se reparten entre marzo y diciembre. Quedan sin votos o con uno solo, sobre todo, empresas de historia corta (DTC, FAN, FCZ, MDS, MSL, TSM, EMT y MSC tienen datos recién desde 2024–2026) y algunas en las que el acumulado no muestra un reinicio claro (FBF, PIN).

## 5. Deudas bancarias y disponibilidades: ¿el mapeo entre esquemas es robusto?

**Deudas bancarias: NO. Se omiten.** Código y nombre coinciden entre esquemas, pero **el contenido de la cuenta cambia** en el paso de 5 a 7 dígitos (2024-T1):

- En 5 dígitos, algunas empresas registraban en "Deudas Bancarias y Financieras" también sus emisiones de valores. En 7 dígitos esas emisiones tienen cuenta propia (2030000 y 2110000 "Deudas por Emisión de Valores"). Verificado en la BD (`CuentaReporte`, reportes `PROCESADO`):
  - **TDE:** en 2023-T4, deudas bancarias LP 2.746.616 sin cuenta de emisiones; en 2024-T1, deudas bancarias LP 1.500.104 **y** emisiones LP 1.157.280. El cociente deuda bancaria / activo cae de 0,385 a 0,216 sin un hecho económico detrás.
  - **NIB:** 485.378 en 2023-T4 (sin emisiones) → 364.345 de deuda bancaria y 74.004 de emisiones en 2024-T1.
  - **EPE y FBF:** aparece una cuenta de emisiones en 2024-T1 que no existía en 2023-T4, y la deuda bancaria salta (EPE: 11.017 → 0; FBF: 0 → 456.699).
  - En total, 4 de las 38 empresas con ambos trimestres cambian la clasificación justo en el cambio de esquema; otras 27 ya separaban las emisiones en 5 dígitos (21300 y 22300).
- Con los datos del snapshot (cambio absoluto trimestral del cociente):

| Cociente | Transición | Pares | Mediana \|Δ\| | Percentil 90 | Saltos > 5 pp |
|---|---|---:|---:|---:|---:|
| Deudas bancarias (CP+LP) / activo | 2023-T4 → 2024-T1 (5 → 7 dígitos) | 38 | 0.0144 | 0.0697 | 21 % |
| Deudas bancarias (CP+LP) / activo | Otros T4 → T1 (mismo esquema) | 415 | 0.0061 | 0.0405 | 8 % |
| Disponibilidades / activo | 2023-T4 → 2024-T1 (5 → 7 dígitos) | 38 | 0.0111 | 0.0491 | 8 % |
| Disponibilidades / activo | Otros T4 → T1 (mismo esquema) | 415 | 0.0122 | 0.0636 | 13 % |

  En la transición de esquema, la mediana del salto de la deuda bancaria es 0.0144 contra 0.0061 en los demás T4 → T1, y los saltos de más de 5 puntos del activo pasan de 8 % a 21 %. Una red entrenada con 2013–2023 vería un quiebre artificial justo antes de los orígenes 2024-T4 y 2025-T4.
- Alternativa no usada (fuera del pedido): sumar deudas bancarias y emisiones de valores en ambos esquemas daría una "deuda financiera" comparable, pero no es la variable pedida.

**Disponibilidades: SÍ. Se usan** (disponibilidades / activo). 11100 y 1010000 se llaman igual en todos los reportes y la transición de esquema no salta más que un T4 → T1 cualquiera (mediana 0.0111 contra 0.0122; saltos > 5 pp 8 % contra 13 %).

## 6. Resultados

### 6.1 Experimento 1 vs. experimento 2 vs. referencias — métrica del criterio 2

MAE de la variación logarítmica, promedio de 3 variables y horizontes 1..3 (2025-T4) o 1..4. Referencias calculadas sobre los pares del experimento 2.

**Pares propios de cada experimento** (veredicto oficial del criterio 2 para v2):

| Origen | Exp. 1 | Exp. 2 | Naive | Naive estacional | Promedio 4 | Mejor referencia | ¿Exp. 2 mejora? | ¿Exp. 1 mejora? | Pares (exp. 2) |
|---|---:|---:|---:|---:|---:|---|---|---|---:|
| 2025-T4 (principal) | 0.07703 | 0.07660 | 0.08172 | 0.08857 | 0.08463 | Naive | Sí | Sí | 369 |
| 2022-T4 | 0.05081 | 0.05086 | 0.05150 | 0.06798 | 0.06147 | Naive | Sí | Sí | 423 |
| 2023-T4 | 0.05700 | 0.05719 | 0.05811 | 0.07462 | 0.06083 | Naive | Sí | Sí | 402 |
| 2024-T4 | 0.05189 | 0.05201 | 0.05501 | 0.07003 | 0.06236 | Naive | Sí | Sí | 429 |

**Intersección de pares:** las features nuevas no cambiaron el universo: los dos experimentos se evalúan sobre exactamente los mismos pares en los 4 orígenes, así que la evaluación sobre la intersección coincide con la de pares propios.

Universo de pares por origen:

| Origen | Pares exp. 1 | Pares exp. 2 | Comunes | Empresas solo en exp. 1 | Empresas solo en exp. 2 |
|---|---:|---:|---:|---|---|
| 2025-T4 | 369 | 369 | 369 | — | — |
| 2022-T4 | 423 | 423 | 423 | — | — |
| 2023-T4 | 402 | 402 | 402 | — | — |
| 2024-T4 | 429 | 429 | 429 | — | — |

### 6.2 Horizonte 1 (métrica del criterio 1)

Pares propios:

| Origen | Exp. 1 | Exp. 2 | Naive | Naive estacional | Promedio 4 | Mejor referencia | ¿Exp. 2 mejora? |
|---|---:|---:|---:|---:|---:|---|---|
| 2025-T4 (principal) | 0.05057 | 0.05101 | 0.05278 | 0.07090 | 0.06165 | Naive | Sí |
| 2022-T4 | 0.05514 | 0.05521 | 0.05509 | 0.05811 | 0.05864 | Naive | No |
| 2023-T4 | 0.04355 | 0.04251 | 0.04216 | 0.05955 | 0.04688 | Naive | No |
| 2024-T4 | 0.05072 | 0.05162 | 0.05255 | 0.06680 | 0.07101 | Naive | Sí |

Los pares son los mismos en los dos experimentos (ver 6.1).

### 6.3 Bootstrap pareado por empresa

10.000 réplicas, semilla 20261206. Se remuestrean empresas con reposición; cada una arrastra todos sus pares (empresa, trimestre, variable) de los 4 orígenes. En cada réplica se recalcula la diferencia de MAE sobre el conjunto agregado de pares, con la mejor referencia de cada origen fija. IC 95 % por percentiles 2,5 y 97,5. "Diferencia (punto)" es la de la muestra original; "media de réplicas", el promedio de las 10.000 diferencias.

| Comparación | MAE modelo | MAE comparado | Diferencia (punto) | Media de réplicas | IC 95 % | ¿IC < 0? | Empresas | Pares |
|---|---:|---:|---:|---:|---|---|---:|---:|
| Exp. 2 − mejor referencia (pares propios, **oficial**) | 0.05876 | 0.06112 | -0.00236 | -0.00237 | [-0.00375, -0.00105] | Sí | 44 | 1623 |
| Exp. 1 − mejor referencia (pares propios, comparación) | 0.05876 | 0.06112 | -0.00236 | -0.00237 | [-0.00387, -0.00099] | Sí | 44 | 1623 |
| Exp. 2 − Exp. 1 (pares comunes, complementario) | 0.05876 | 0.05876 | +3.5e-07 | +2.6e-06 | [-0.00061, +0.00069] | No | 44 | 1623 |

La última fila no es parte de ningún criterio: responde si las features nuevas mejoran a la red v1 sobre los mismos pares.

**Lectura:** la red (v1 o v2) mejora a la naive en 4 % del MAE agregado (0.05876 contra 0.06112), y esa mejora es significativa con esta prueba. La ventaja aparece sobre todo en h = 2..4: en h = 1 la red pierde contra la naive en 2 de los 3 orígenes de robustez (sección 6.2). Las features nuevas no agregan nada medible: la diferencia entre v2 y v1 es +3.5e-07 con IC 95 % [-0.00061, +0.00069].

### 6.4 Selección por origen (validación interna, red v2)

**Origen 2025-T4**

| Configuración | Puntaje validación (MAE variación) | Épocas por semilla | Elegida |
|---|---:|---|---|
| mlp_v4_o32 | 0.0498 | [27, 42, 43] |  |
| mlp_v4_o64 | 0.0496 | [27, 18, 42] |  |
| mlp_v6_o32 | 0.0483 | [100, 77, 27] | **sí** |
| mlp_v6_o64 | 0.0483 | [35, 14, 12] |  |
| gru_v4_o16 | 0.0500 | [88, 113, 53] |  |
| gru_v4_o32 | 0.0497 | [58, 27, 68] |  |
| gru_v6_o16 | 0.0486 | [77, 47, 31] |  |
| gru_v6_o32 | 0.0487 | [31, 27, 30] |  |
| mlp_v6_o32_sincal | 0.0487 | [32, 41, 44] |  |

**Origen 2022-T4**

| Configuración | Puntaje validación (MAE variación) | Épocas por semilla | Elegida |
|---|---:|---|---|
| mlp_v4_o32 | 0.0528 | [8, 8, 8] |  |
| mlp_v4_o64 | 0.0530 | [4, 5, 2] |  |
| mlp_v6_o32 | 0.0524 | [5, 7, 4] |  |
| mlp_v6_o64 | 0.0523 | [1, 4, 3] |  |
| gru_v4_o16 | 0.0530 | [28, 13, 20] |  |
| gru_v4_o32 | 0.0525 | [14, 14, 7] |  |
| gru_v6_o16 | 0.0524 | [43, 12, 27] |  |
| gru_v6_o32 | 0.0521 | [14, 18, 7] | **sí** |
| gru_v6_o32_sincal | 0.0522 | [20, 7, 13] |  |

**Origen 2023-T4**

| Configuración | Puntaje validación (MAE variación) | Épocas por semilla | Elegida |
|---|---:|---|---|
| mlp_v4_o32 | 0.0481 | [40, 33, 11] |  |
| mlp_v4_o64 | 0.0481 | [18, 11, 14] |  |
| mlp_v6_o32 | 0.0484 | [26, 30, 33] |  |
| mlp_v6_o64 | 0.0481 | [13, 16, 10] |  |
| gru_v4_o16 | 0.0483 | [64, 46, 45] |  |
| gru_v4_o32 | 0.0479 | [71, 37, 39] | **sí** |
| gru_v6_o16 | 0.0487 | [7, 42, 44] |  |
| gru_v6_o32 | 0.0482 | [44, 60, 6] |  |
| gru_v4_o32_sincal | 0.0482 | [31, 41, 46] |  |

**Origen 2024-T4**

| Configuración | Puntaje validación (MAE variación) | Épocas por semilla | Elegida |
|---|---:|---|---|
| mlp_v4_o32 | 0.0575 | [19, 17, 18] |  |
| mlp_v4_o64 | 0.0574 | [8, 15, 8] |  |
| mlp_v6_o32 | 0.0597 | [25, 18, 29] |  |
| mlp_v6_o64 | 0.0596 | [14, 10, 16] |  |
| gru_v4_o16 | 0.0574 | [40, 41, 25] |  |
| gru_v4_o32 | 0.0572 | [25, 17, 28] | **sí** |
| gru_v6_o16 | 0.0592 | [49, 31, 39] |  |
| gru_v6_o32 | 0.0589 | [29, 21, 27] |  |
| gru_v4_o32_sincal | 0.0573 | [30, 19, 19] |  |

### 6.5 Red v2 vs. referencias por horizonte y variable (MAE de la variación)

#### Origen 2025-T4 (principal)

Empresas con pronóstico de la red v2: 42. Para 2026-T4 no hay datos publicados: el horizonte 4 no se evalúa.

| h | Modelo | Activo | Pasivo | Patrimonio | Promedio | n (act/pas/pat) |
|---|---|---:|---:|---:|---:|---|
| 1 | Red elegida | 0.0379 | 0.0668 | 0.0483 | 0.0510 | 41/41/41 |
| 1 | Mejor MLP | 0.0379 | 0.0668 | 0.0483 | 0.0510 | 41/41/41 |
| 1 | Mejor GRU | 0.0366 | 0.0644 | 0.0530 | 0.0513 | 41/41/41 |
| 1 | Naive | 0.0378 | 0.0683 | 0.0523 | 0.0528 | 41/41/41 |
| 1 | Naive estacional | 0.0544 | 0.0988 | 0.0595 | 0.0709 | 41/41/41 |
| 1 | Promedio últimas 4 | 0.0442 | 0.0787 | 0.0620 | 0.0617 | 41/41/41 |
| 2 | Red elegida | 0.0588 | 0.1201 | 0.0697 | 0.0829 | 41/41/41 |
| 2 | Mejor MLP | 0.0588 | 0.1201 | 0.0697 | 0.0829 | 41/41/41 |
| 2 | Mejor GRU | 0.0617 | 0.1239 | 0.0726 | 0.0861 | 41/41/41 |
| 2 | Naive | 0.0620 | 0.1262 | 0.0781 | 0.0888 | 41/41/41 |
| 2 | Naive estacional | 0.0671 | 0.1504 | 0.0806 | 0.0994 | 41/41/41 |
| 2 | Promedio últimas 4 | 0.0595 | 0.1244 | 0.0844 | 0.0895 | 41/41/41 |
| 3 | Red elegida | 0.0617 | 0.1006 | 0.1254 | 0.0959 | 41/41/41 |
| 3 | Mejor MLP | 0.0617 | 0.1006 | 0.1254 | 0.0959 | 41/41/41 |
| 3 | Mejor GRU | 0.0624 | 0.1031 | 0.1278 | 0.0977 | 41/41/41 |
| 3 | Naive | 0.0690 | 0.1023 | 0.1396 | 0.1036 | 41/41/41 |
| 3 | Naive estacional | 0.0603 | 0.1009 | 0.1250 | 0.0954 | 41/41/41 |
| 3 | Promedio últimas 4 | 0.0646 | 0.1121 | 0.1317 | 0.1028 | 41/41/41 |

#### Origen 2022-T4

Empresas con pronóstico de la red v2: 37.

| h | Modelo | Activo | Pasivo | Patrimonio | Promedio | n (act/pas/pat) |
|---|---|---:|---:|---:|---:|---|
| 1 | Red elegida | 0.0379 | 0.0922 | 0.0355 | 0.0552 | 36/36/36 |
| 1 | Mejor MLP | 0.0373 | 0.0915 | 0.0354 | 0.0547 | 36/36/36 |
| 1 | Mejor GRU | 0.0379 | 0.0922 | 0.0355 | 0.0552 | 36/36/36 |
| 1 | Naive | 0.0391 | 0.0941 | 0.0320 | 0.0551 | 36/36/36 |
| 1 | Naive estacional | 0.0369 | 0.0949 | 0.0425 | 0.0581 | 36/36/36 |
| 1 | Promedio últimas 4 | 0.0434 | 0.0938 | 0.0387 | 0.0586 | 36/36/36 |
| 2 | Red elegida | 0.0293 | 0.0582 | 0.0319 | 0.0398 | 35/35/35 |
| 2 | Mejor MLP | 0.0305 | 0.0593 | 0.0343 | 0.0414 | 35/35/35 |
| 2 | Mejor GRU | 0.0293 | 0.0582 | 0.0319 | 0.0398 | 35/35/35 |
| 2 | Naive | 0.0308 | 0.0596 | 0.0351 | 0.0418 | 35/35/35 |
| 2 | Naive estacional | 0.0483 | 0.1015 | 0.0363 | 0.0620 | 35/35/35 |
| 2 | Promedio últimas 4 | 0.0332 | 0.0856 | 0.0332 | 0.0507 | 35/35/35 |
| 3 | Red elegida | 0.0356 | 0.1328 | 0.0348 | 0.0677 | 35/35/35 |
| 3 | Mejor MLP | 0.0370 | 0.1333 | 0.0360 | 0.0688 | 35/35/35 |
| 3 | Mejor GRU | 0.0356 | 0.1328 | 0.0348 | 0.0677 | 35/35/35 |
| 3 | Naive | 0.0359 | 0.1343 | 0.0358 | 0.0686 | 35/35/35 |
| 3 | Naive estacional | 0.0435 | 0.1554 | 0.0291 | 0.0760 | 35/35/35 |
| 3 | Promedio últimas 4 | 0.0414 | 0.1635 | 0.0399 | 0.0816 | 35/35/35 |
| 4 | Red elegida | 0.0324 | 0.0667 | 0.0231 | 0.0407 | 35/35/35 |
| 4 | Mejor MLP | 0.0309 | 0.0649 | 0.0244 | 0.0401 | 35/35/35 |
| 4 | Mejor GRU | 0.0324 | 0.0667 | 0.0231 | 0.0407 | 35/35/35 |
| 4 | Naive | 0.0301 | 0.0647 | 0.0265 | 0.0404 | 35/35/35 |
| 4 | Naive estacional | 0.0475 | 0.1482 | 0.0315 | 0.0758 | 35/35/35 |
| 4 | Promedio últimas 4 | 0.0437 | 0.0920 | 0.0292 | 0.0550 | 35/35/35 |

#### Origen 2023-T4

Empresas con pronóstico de la red v2: 35.

| h | Modelo | Activo | Pasivo | Patrimonio | Promedio | n (act/pas/pat) |
|---|---|---:|---:|---:|---:|---|
| 1 | Red elegida | 0.0268 | 0.0609 | 0.0399 | 0.0425 | 33/33/33 |
| 1 | Mejor MLP | 0.0265 | 0.0670 | 0.0371 | 0.0436 | 33/33/33 |
| 1 | Mejor GRU | 0.0268 | 0.0609 | 0.0399 | 0.0425 | 33/33/33 |
| 1 | Naive | 0.0231 | 0.0647 | 0.0387 | 0.0422 | 33/33/33 |
| 1 | Naive estacional | 0.0490 | 0.1005 | 0.0292 | 0.0596 | 33/33/33 |
| 1 | Promedio últimas 4 | 0.0272 | 0.0713 | 0.0421 | 0.0469 | 33/33/33 |
| 2 | Red elegida | 0.0282 | 0.0550 | 0.0276 | 0.0370 | 32/32/32 |
| 2 | Mejor MLP | 0.0281 | 0.0547 | 0.0295 | 0.0374 | 32/32/32 |
| 2 | Mejor GRU | 0.0282 | 0.0550 | 0.0276 | 0.0370 | 32/32/32 |
| 2 | Naive | 0.0246 | 0.0558 | 0.0299 | 0.0368 | 32/32/32 |
| 2 | Naive estacional | 0.0365 | 0.0709 | 0.0397 | 0.0490 | 32/32/32 |
| 2 | Promedio últimas 4 | 0.0325 | 0.0623 | 0.0298 | 0.0415 | 32/32/32 |
| 3 | Red elegida | 0.0429 | 0.0989 | 0.0448 | 0.0622 | 34/34/34 |
| 3 | Mejor MLP | 0.0415 | 0.0963 | 0.0446 | 0.0608 | 34/34/34 |
| 3 | Mejor GRU | 0.0429 | 0.0989 | 0.0448 | 0.0622 | 34/34/34 |
| 3 | Naive | 0.0425 | 0.0972 | 0.0528 | 0.0641 | 34/34/34 |
| 3 | Naive estacional | 0.0532 | 0.1855 | 0.0480 | 0.0956 | 34/34/34 |
| 3 | Promedio últimas 4 | 0.0451 | 0.1271 | 0.0468 | 0.0730 | 34/34/34 |
| 4 | Red elegida | 0.0582 | 0.1388 | 0.0644 | 0.0871 | 35/35/35 |
| 4 | Mejor MLP | 0.0580 | 0.1396 | 0.0651 | 0.0876 | 35/35/35 |
| 4 | Mejor GRU | 0.0582 | 0.1388 | 0.0644 | 0.0871 | 35/35/35 |
| 4 | Naive | 0.0588 | 0.1399 | 0.0695 | 0.0894 | 35/35/35 |
| 4 | Naive estacional | 0.0647 | 0.1482 | 0.0700 | 0.0943 | 35/35/35 |
| 4 | Promedio últimas 4 | 0.0532 | 0.1229 | 0.0698 | 0.0820 | 35/35/35 |

#### Origen 2024-T4

Empresas con pronóstico de la red v2: 36.

| h | Modelo | Activo | Pasivo | Patrimonio | Promedio | n (act/pas/pat) |
|---|---|---:|---:|---:|---:|---|
| 1 | Red elegida | 0.0398 | 0.0644 | 0.0506 | 0.0516 | 36/36/36 |
| 1 | Mejor MLP | 0.0405 | 0.0662 | 0.0484 | 0.0517 | 36/36/36 |
| 1 | Mejor GRU | 0.0398 | 0.0644 | 0.0506 | 0.0516 | 36/36/36 |
| 1 | Naive | 0.0395 | 0.0666 | 0.0516 | 0.0526 | 36/36/36 |
| 1 | Naive estacional | 0.0491 | 0.0928 | 0.0585 | 0.0668 | 36/36/36 |
| 1 | Promedio últimas 4 | 0.0576 | 0.0941 | 0.0613 | 0.0710 | 36/36/36 |
| 2 | Red elegida | 0.0568 | 0.1044 | 0.0423 | 0.0678 | 36/36/36 |
| 2 | Mejor MLP | 0.0548 | 0.1037 | 0.0417 | 0.0668 | 36/36/36 |
| 2 | Mejor GRU | 0.0568 | 0.1044 | 0.0423 | 0.0678 | 36/36/36 |
| 2 | Naive | 0.0604 | 0.1084 | 0.0492 | 0.0727 | 36/36/36 |
| 2 | Naive estacional | 0.0489 | 0.0990 | 0.0517 | 0.0666 | 36/36/36 |
| 2 | Promedio últimas 4 | 0.0613 | 0.1082 | 0.0483 | 0.0726 | 36/36/36 |
| 3 | Red elegida | 0.0324 | 0.0566 | 0.0348 | 0.0413 | 36/36/36 |
| 3 | Mejor MLP | 0.0316 | 0.0581 | 0.0331 | 0.0409 | 36/36/36 |
| 3 | Mejor GRU | 0.0324 | 0.0566 | 0.0348 | 0.0413 | 36/36/36 |
| 3 | Naive | 0.0341 | 0.0583 | 0.0423 | 0.0449 | 36/36/36 |
| 3 | Naive estacional | 0.0475 | 0.0922 | 0.0419 | 0.0605 | 36/36/36 |
| 3 | Promedio últimas 4 | 0.0408 | 0.0730 | 0.0457 | 0.0532 | 36/36/36 |
| 4 | Red elegida | 0.0378 | 0.0608 | 0.0434 | 0.0473 | 35/35/35 |
| 4 | Mejor MLP | 0.0381 | 0.0624 | 0.0435 | 0.0480 | 35/35/35 |
| 4 | Mejor GRU | 0.0378 | 0.0608 | 0.0434 | 0.0473 | 35/35/35 |
| 4 | Naive | 0.0399 | 0.0591 | 0.0508 | 0.0499 | 35/35/35 |
| 4 | Naive estacional | 0.0666 | 0.1114 | 0.0807 | 0.0862 | 35/35/35 |
| 4 | Promedio últimas 4 | 0.0417 | 0.0641 | 0.0522 | 0.0527 | 35/35/35 |

## 7. Bandas conformal

### 7.1 Método

Las bandas del experimento 1 salían de los cuantiles 10/90 % de los residuos de **una sola** validación interna (un año), y cubrieron menos de lo prometido. Ahora se usa **split conformal rolling**, por horizonte h y variable:

1. Se corre el backtesting completo (mismo protocolo: selección, reentrenamiento, pronóstico) en los cierres de año 2018-T4 a 2025-T4.
2. Residuo de cada par con origen C: r = log(x_{C+h} / x_C) − suma de las variaciones predichas 1..h. Es el error del **nivel** en escala logarítmica, así que el nivel real cae en la banda [x̂·e^lo, x̂·e^hi] si y solo si lo ≤ r ≤ hi.
3. Para un origen de prueba O se juntan los residuos de los orígenes C ≤ O−4 (cuyo horizonte 4 ya se conocía en O): 2018–2021 para 2022-T4, …, 2018–2024 para 2025-T4. **Nunca** residuos de O ni posteriores.
4. Con n residuos y α = 0,2: lo = k_inf-ésimo menor, k_inf = ⌊(n+1)·0,1⌋; hi = k_sup-ésimo menor, k_sup = ⌈(n+1)·0,9⌉ (corrección de muestra finita). Si los residuos fueran intercambiables, cada cola fallaría con probabilidad ≤ 10 % y la cobertura sería ≥ 80 %. No lo son del todo (años con shocks distintos), así que la cobertura real se mide en la prueba.

Se aplicó igual a la red v1 (con sus propios backtests) y a la red v2. "Original" es la banda de cada experimento con el método del experimento 1, medida sobre los mismos pares.

### 7.2 Cobertura real en los orígenes de prueba (objetivo 80 %)

Global, por origen y por variable (entre paréntesis, número de pares):

| Ámbito | Exp. 2 conformal | Exp. 2 original | Exp. 1 conformal | Exp. 1 original |
|---|---:|---:|---:|---:|
| Origen 2025-T4 | 63 % (372) | 68 % (372) | 65 % (372) | 67 % (372) |
| Origen 2022-T4 | 80 % (426) | 79 % (426) | 81 % (426) | 78 % (426) |
| Origen 2023-T4 | 79 % (411) | 72 % (411) | 78 % (411) | 73 % (411) |
| Origen 2024-T4 | 80 % (429) | 77 % (429) | 78 % (429) | 78 % (429) |
| Variable activo | 75 % (546) | 75 % (546) | 74 % (546) | 73 % (546) |
| Variable pasivo | 79 % (546) | 75 % (546) | 80 % (546) | 77 % (546) |
| Variable patrimonio | 73 % (546) | 72 % (546) | 73 % (546) | 72 % (546) |
| **Global** | **76 % (1638)** | **74 % (1638)** | **76 % (1638)** | **74 % (1638)** |

Por horizonte y variable (los 4 orígenes de prueba juntos):

| h | Variable | Exp. 2 conformal | Exp. 2 original | Exp. 1 conformal | Exp. 1 original |
|---|---|---:|---:|---:|---:|
| 1 | activo | 75 % (146) | 72 % (146) | 77 % (146) | 75 % (146) |
| 1 | pasivo | 82 % (146) | 77 % (146) | 83 % (146) | 80 % (146) |
| 1 | patrimonio | 71 % (146) | 73 % (146) | 72 % (146) | 72 % (146) |
| 2 | activo | 74 % (147) | 76 % (147) | 72 % (147) | 70 % (147) |
| 2 | pasivo | 76 % (147) | 78 % (147) | 78 % (147) | 78 % (147) |
| 2 | patrimonio | 72 % (147) | 76 % (147) | 73 % (147) | 73 % (147) |
| 3 | activo | 72 % (147) | 76 % (147) | 72 % (147) | 74 % (147) |
| 3 | pasivo | 77 % (147) | 75 % (147) | 78 % (147) | 76 % (147) |
| 3 | patrimonio | 71 % (147) | 69 % (147) | 69 % (147) | 69 % (147) |
| 4 | activo | 78 % (106) | 77 % (106) | 75 % (106) | 75 % (106) |
| 4 | pasivo | 85 % (106) | 72 % (106) | 85 % (106) | 75 % (106) |
| 4 | patrimonio | 80 % (106) | 70 % (106) | 78 % (106) | 73 % (106) |

**Lectura:** las bandas conformal suben la cobertura global de 74 % a 76 % (red v1) y de 74 % a 76 % (red v2), y quedan cerca del 80 % en 2022-T4, 2023-T4 y 2024-T4. Pero en el origen principal 2025-T4 cubren solo 63 % (red v2): 2026 tuvo variaciones más grandes que los años de calibración, y una banda calibrada con el pasado no lo anticipa. La mejora es real pero chica; las bandas siguen siendo orientativas.

### 7.3 Bandas del modelo guardado (red v2, origen 2025-T4)

| h | Variable | Inferior (log) | Superior (log) | Ancho en % del nivel predicho | Residuos | Orígenes |
|---|---|---:|---:|---|---:|---|
| 1 | activo | -0.0534 | 0.0533 | -5.2 % a +5.5 % | 230 | 2018-T4..2024-T4 |
| 1 | pasivo | -0.0973 | 0.1535 | -9.3 % a +16.6 % | 230 | 2018-T4..2024-T4 |
| 1 | patrimonio | -0.0668 | 0.0298 | -6.5 % a +3.0 % | 230 | 2018-T4..2024-T4 |
| 2 | activo | -0.0566 | 0.0955 | -5.5 % a +10.0 % | 229 | 2018-T4..2024-T4 |
| 2 | pasivo | -0.1142 | 0.1962 | -10.8 % a +21.7 % | 229 | 2018-T4..2024-T4 |
| 2 | patrimonio | -0.0859 | 0.0715 | -8.2 % a +7.4 % | 229 | 2018-T4..2024-T4 |
| 3 | activo | -0.0738 | 0.1146 | -7.1 % a +12.1 % | 231 | 2018-T4..2024-T4 |
| 3 | pasivo | -0.1433 | 0.2403 | -13.4 % a +27.2 % | 231 | 2018-T4..2024-T4 |
| 3 | patrimonio | -0.1032 | 0.1058 | -9.8 % a +11.2 % | 231 | 2018-T4..2024-T4 |
| 4 | activo | -0.0867 | 0.1608 | -8.3 % a +17.4 % | 228 | 2018-T4..2024-T4 |
| 4 | pasivo | -0.2006 | 0.3033 | -18.2 % a +35.4 % | 228 | 2018-T4..2024-T4 |
| 4 | patrimonio | -0.1130 | 0.1341 | -10.7 % a +14.4 % | 228 | 2018-T4..2024-T4 |

## 8. Gráficos: red v2 con bandas conformal (origen 2025-T4)

Nivel en millones de Bs. Línea negra: real; azul: red v2 con su banda conformal 80 %; naranja punteada: la mejor referencia del origen principal según el criterio 2 (Naive). La línea vertical marca el origen.

![proyeccion_DIN](img/v2/proyeccion_DIN.png)

![proyeccion_IEL](img/v2/proyeccion_IEL.png)

![proyeccion_TCB](img/v2/proyeccion_TCB.png)

![proyeccion_TDE](img/v2/proyeccion_TDE.png)

## 9. Limitaciones

- **Criterio 2 fijado después de ver el experimento 1:** se declaró así en el documento del criterio. Agrega horizontes y una prueba de significancia, pero no es ciego al experimento 1, y el experimento 1 ya lo cumple. Por eso el "cumple" de la red v2 no prueba el valor de las features nuevas; solo dice que la red, medida en h = 1..4, supera a la mejor referencia.
- **Muestra chica para la significancia:** el bootstrap remuestrea 44 empresas. El IC queda debajo de 0, pero cerca (-0.00105); la mejora es chica en términos prácticos y diferencias de milésimas entre v1 y v2 no se distinguen del azar.
- **Inferencia del cierre:** 18 de 52 empresas quedan con cierre dudoso en 2025-T4 (historia corta, años con pérdidas o un posible cambio de cierre, como FIN o PAR). Para ellas la feature es el acumulado, que mezcla trimestres distintos del año fiscal.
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

Artefactos en `backend/ml_models/proyeccion/v2/`: `pesos.pt`, `escalador.json`, `config.json` (hash del snapshot, versiones y bandas conformal), `metricas.json` y `predicciones_backtesting.csv`. Los artefactos del experimento 1 (`v1/`) no se tocan. Duración de esta corrida: 11.5 minutos en CPU.
