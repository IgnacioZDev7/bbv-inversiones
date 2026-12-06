# Informe de la red neuronal de proyección financiera

## 1. Resumen y veredicto

**La red NO cumple el criterio de aceptación fijado.**

- **Criterio** (docs/ml/criterio_aceptacion.md, fijado antes de entrenar): la red debe mejorar el MAE de la variación logarítmica en h = 1 (promedio de activo, pasivo y patrimonio) frente a la **mejor** referencia en el origen principal 2025-T4 **y** en al menos 2 de los 3 orígenes de robustez.
- **Origen principal 2025-T4:** red 0.05057 vs. mejor referencia (Naive) 0.05278 → mejora.
- **Robustez:** la red mejora en 1 de 3 orígenes.
- **Veredicto:** no cumple. Se informa tal cual, sin cambiar el criterio.
- **Modelo elegido** (por validación interna del origen 2025-T4, no por 2026): `mlp_v6_o64` (perceptrón multicapa), ensamble de 3 semillas.

MAE de la variación logarítmica en h = 1, promedio de las 3 variables (mismo conjunto de pares para todos los modelos):

| Origen | Red (config.) | Red | Naive | Naive estacional | Promedio 4 | Mejor referencia | ¿Mejora? |
|---|---|---:|---:|---:|---:|---|---|
| 2025-T4 (principal) | mlp_v6_o64 | 0.05057 | 0.05278 | 0.07090 | 0.06165 | Naive | Sí |
| 2022-T4 | gru_v6_o16 | 0.05514 | 0.05509 | 0.05811 | 0.05864 | Naive | No |
| 2023-T4 | mlp_v4_o64 | 0.04355 | 0.04216 | 0.05955 | 0.04688 | Naive | No |
| 2024-T4 | gru_v4_o32 | 0.05072 | 0.05255 | 0.06680 | 0.07101 | Naive | Sí |

Una variación logarítmica de 0,05 equivale aproximadamente a un error de ±5 % en el cambio trimestral.

## 2. Datos usados

- **Fuente:** `ReporteFinanciero` en estado `PROCESADO` (totales `total_activo`, `total_pasivo`, `total_patrimonio` en miles de Bs), extraídos a un snapshot CSV.
  - Snapshot: `backend/data/proyeccion/snapshot_reportes_procesados.csv`, SHA-256 `2c5b40491d279aa500739cdec9734950eaf512ed041e19db3008a6ec3d6c2433`.
  - Reportes en el snapshot: 2013 (todas las empresas); en el universo: 1970.
- **Universo:** 52 empresas de 10 sectores. Se excluyen BIT (titularizadora) y CJN (cooperativa). AGU y MSC entrenan con su historia pero no se evalúan en 2026.
- **Periodo:** 2013-T1 a 2026-T3.
- **Huecos:** 26 trimestres faltantes dentro de la vida observada de las empresas (reportes en `REVISION`, `ERROR` o ausentes). No se rellenan: las ventanas no los cruzan.
- **Variaciones inexistentes por valores ≤ 0:** activo 0, pasivo 0, patrimonio 0. Si x_t o x_{t−1} es ≤ 0 (p. ej. patrimonio negativo), la variación no existe y se trata como hueco de esa variable. En los datos actuales no hay ninguno.
- **Trimestres con las 3 variaciones calculables** (empresa × trimestre): 1904.

Ventanas y empresas por origen (configuración elegida en cada uno):

| Origen | Config. elegida | Ventanas entren. interno (≤ O−4) | Ventanas validación (O−3..O) | Ventanas entren. final (≤ O) | Empresas evaluadas |
|---|---|---:|---:|---:|---:|
| 2025-T4 | mlp_v6_o64 | 1265 | 147 | 1412 | 42 |
| 2022-T4 | gru_v6_o16 | 844 | 144 | 988 | 37 |
| 2023-T4 | mlp_v4_o64 | 1076 | 142 | 1218 | 35 |
| 2024-T4 | gru_v4_o32 | 1218 | 143 | 1361 | 36 |

Una ventana es una (empresa, trimestre de origen) con todos sus rezagos disponibles. Las empresas evaluadas son las que tienen una ventana completa de 6 variaciones hasta el origen (la necesitan todas las redes de la búsqueda y las referencias), dato real y dato del origen.

## 3. Método

### 3.1 Objetivo y features
- Objetivo: variación logarítmica trimestral `log(x_t / x_{t−1})` de activo, pasivo y patrimonio.
- Features: rezagos de las variaciones de las 3 variables (ventana de 4 o 6 trimestres, elegida en validación), trimestre del año del primer trimestre pronosticado (one-hot) y sector (one-hot, 10 sectores).
- Escalado robusto por variable (mediana e IQR/1,349), ajustado **solo con las ventanas de entrenamiento de cada corrida**. Los rezagos escalados se recortan a ±5 para limitar el efecto de variaciones extremas en bases chicas.

### 3.2 Modelos
- **MLP:** entrada aplanada → 2 capas ocultas ReLU con dropout 0,1 → 12 salidas (4 horizontes × 3 variables).
- **GRU:** la secuencia de rezagos pasa por una GRU de una capa; su último estado se concatena con trimestre y sector → capa oculta ReLU → 12 salidas.
- Pérdida L1 enmascarada sobre los objetivos escalados (los objetivos inexistentes no cuentan). L1 estima la mediana, coherente con evaluar por MAE.
- Adam (tasa 1e-3, decaimiento 1e-4), lotes de 128, hasta 300 épocas, early stopping con paciencia de 30 sobre la validación interna.
- PyTorch en CPU, semillas fijas (`random`, `numpy`, `torch`) y `torch.use_deterministic_algorithms(True)`. Cada configuración es un ensamble de 3 semillas (20261206, 20261207, 20261208); la predicción es el promedio.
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
- MAE de la variación logarítmica: la del trimestre h vs. h−1 de la trayectoria predicha, contra `log(x_{O+h} / x_{O+h−1})` real.
- MAE de niveles en Bs (miles × 1000): nivel predicho = x_O · exp(suma de variaciones 1..h).
- sMAPE de niveles: 100 · media(2|r − p| / (|r| + |p|)). No se usa MAPE.
- Solo pares (empresa, trimestre) con valor real y valor del origen, y el **mismo conjunto de pares** para la red y las referencias.

### 3.7 Incertidumbre
Bandas por horizonte con los cuantiles 10 % y 90 % de los residuos (real − predicho) de la **validación interna** del modelo elegido (entrenado con datos ≤ O−4). El residuo se calcula sobre la **suma** de variaciones 1..h, de modo que el error se acumula en el espacio logarítmico; luego se lleva a niveles: banda = x_O · exp(suma predicha + cuantil). Es una banda nominal del 80 %; su cobertura real en la prueba se muestra en la sección 4.3. Con pocos residuos para h = 4 (solo el origen O−4 los aporta), las bandas largas son menos estables.

## 4. Resultados

### 4.1 Selección por origen (validación interna)

**Origen 2025-T4**

| Configuración | Puntaje validación (MAE variación) | Épocas por semilla | Elegida |
|---|---:|---|---|
| mlp_v4_o32 | 0.0502 | [32, 113, 37] |  |
| mlp_v4_o64 | 0.0502 | [19, 18, 30] |  |
| mlp_v6_o32 | 0.0486 | [23, 57, 43] |  |
| mlp_v6_o64 | 0.0484 | [21, 31, 48] | **sí** |
| gru_v4_o16 | 0.0503 | [64, 22, 40] |  |
| gru_v4_o32 | 0.0504 | [30, 33, 30] |  |
| gru_v6_o16 | 0.0490 | [43, 101, 56] |  |
| gru_v6_o32 | 0.0488 | [49, 53, 35] |  |

**Origen 2022-T4**

| Configuración | Puntaje validación (MAE variación) | Épocas por semilla | Elegida |
|---|---:|---|---|
| mlp_v4_o32 | 0.0531 | [9, 14, 13] |  |
| mlp_v4_o64 | 0.0530 | [4, 7, 7] |  |
| mlp_v6_o32 | 0.0525 | [7, 8, 9] |  |
| mlp_v6_o64 | 0.0525 | [6, 4, 1] |  |
| gru_v4_o16 | 0.0528 | [26, 27, 19] |  |
| gru_v4_o32 | 0.0530 | [9, 14, 13] |  |
| gru_v6_o16 | 0.0523 | [71, 22, 21] | **sí** |
| gru_v6_o32 | 0.0524 | [8, 21, 25] |  |

**Origen 2023-T4**

| Configuración | Puntaje validación (MAE variación) | Épocas por semilla | Elegida |
|---|---:|---|---|
| mlp_v4_o32 | 0.0481 | [37, 78, 13] |  |
| mlp_v4_o64 | 0.0480 | [19, 25, 25] | **sí** |
| mlp_v6_o32 | 0.0482 | [45, 36, 41] |  |
| mlp_v6_o64 | 0.0481 | [25, 28, 24] |  |
| gru_v4_o16 | 0.0485 | [40, 69, 46] |  |
| gru_v4_o32 | 0.0483 | [72, 41, 57] |  |
| gru_v6_o16 | 0.0488 | [10, 52, 9] |  |
| gru_v6_o32 | 0.0486 | [50, 38, 5] |  |

**Origen 2024-T4**

| Configuración | Puntaje validación (MAE variación) | Épocas por semilla | Elegida |
|---|---:|---|---|
| mlp_v4_o32 | 0.0577 | [62, 50, 57] |  |
| mlp_v4_o64 | 0.0576 | [52, 39, 33] |  |
| mlp_v6_o32 | 0.0597 | [108, 62, 79] |  |
| mlp_v6_o64 | 0.0605 | [18, 19, 27] |  |
| gru_v4_o16 | 0.0577 | [106, 71, 47] |  |
| gru_v4_o32 | 0.0574 | [23, 65, 90] | **sí** |
| gru_v6_o16 | 0.0596 | [64, 68, 44] |  |
| gru_v6_o32 | 0.0597 | [29, 33, 39] |  |

### 4.2 Red vs. referencias por origen, horizonte y variable

#### Origen 2025-T4 (principal)

Empresas evaluadas: 42. Para 2026-T4 no hay datos publicados: el horizonte 4 no se evalúa.

MAE de la variación logarítmica:

| h | Modelo | Activo | Pasivo | Patrimonio | Promedio | n (act/pas/pat) |
|---|---|---:|---:|---:|---:|---|
| 1 | Red elegida | 0.0369 | 0.0654 | 0.0493 | 0.0506 | 41/41/41 |
| 1 | Mejor MLP | 0.0369 | 0.0654 | 0.0493 | 0.0506 | 41/41/41 |
| 1 | Mejor GRU | 0.0357 | 0.0631 | 0.0538 | 0.0509 | 41/41/41 |
| 1 | Naive | 0.0378 | 0.0683 | 0.0523 | 0.0528 | 41/41/41 |
| 1 | Naive estacional | 0.0544 | 0.0988 | 0.0595 | 0.0709 | 41/41/41 |
| 1 | Promedio últimas 4 | 0.0442 | 0.0787 | 0.0620 | 0.0617 | 41/41/41 |
| 2 | Red elegida | 0.0613 | 0.1238 | 0.0733 | 0.0861 | 41/41/41 |
| 2 | Mejor MLP | 0.0613 | 0.1238 | 0.0733 | 0.0861 | 41/41/41 |
| 2 | Mejor GRU | 0.0611 | 0.1250 | 0.0728 | 0.0863 | 41/41/41 |
| 2 | Naive | 0.0620 | 0.1262 | 0.0781 | 0.0888 | 41/41/41 |
| 2 | Naive estacional | 0.0671 | 0.1504 | 0.0806 | 0.0994 | 41/41/41 |
| 2 | Promedio últimas 4 | 0.0595 | 0.1244 | 0.0844 | 0.0895 | 41/41/41 |
| 3 | Red elegida | 0.0594 | 0.0940 | 0.1298 | 0.0944 | 41/41/41 |
| 3 | Mejor MLP | 0.0594 | 0.0940 | 0.1298 | 0.0944 | 41/41/41 |
| 3 | Mejor GRU | 0.0612 | 0.0998 | 0.1289 | 0.0966 | 41/41/41 |
| 3 | Naive | 0.0690 | 0.1023 | 0.1396 | 0.1036 | 41/41/41 |
| 3 | Naive estacional | 0.0603 | 0.1009 | 0.1250 | 0.0954 | 41/41/41 |
| 3 | Promedio últimas 4 | 0.0646 | 0.1121 | 0.1317 | 0.1028 | 41/41/41 |

Niveles (MAE en Bs y sMAPE):

| h | Modelo | MAE activo (Bs) | MAE pasivo (Bs) | MAE patrimonio (Bs) | sMAPE act. | sMAPE pas. | sMAPE pat. |
|---|---|---:|---:|---:|---:|---:|---:|
| 1 | Red elegida | 62.815.690 | 58.319.626 | 49.528.344 | 3.69 % | 6.54 % | 4.93 % |
| 1 | Naive | 67.674.292 | 59.868.500 | 54.870.675 | 3.78 % | 6.82 % | 5.22 % |
| 1 | Naive estacional | 156.642.910 | 109.438.094 | 91.819.050 | 5.38 % | 9.79 % | 5.90 % |
| 1 | Promedio últimas 4 | 99.210.393 | 84.755.532 | 54.470.062 | 4.42 % | 7.85 % | 6.19 % |
| 2 | Red elegida | 161.560.083 | 111.332.071 | 76.257.997 | 6.99 % | 13.28 % | 8.51 % |
| 2 | Naive | 181.771.265 | 122.422.214 | 77.940.345 | 7.60 % | 13.86 % | 8.59 % |
| 2 | Naive estacional | 303.303.861 | 232.806.177 | 127.344.073 | 8.86 % | 16.30 % | 11.18 % |
| 2 | Promedio últimas 4 | 192.248.110 | 109.284.756 | 103.035.673 | 7.85 % | 13.79 % | 10.74 % |
| 3 | Red elegida | 300.254.319 | 171.971.462 | 160.493.477 | 11.45 % | 18.64 % | 17.22 % |
| 3 | Naive | 320.802.190 | 183.343.728 | 171.345.197 | 12.38 % | 19.58 % | 18.21 % |
| 3 | Naive estacional | 401.865.721 | 296.091.092 | 185.408.748 | 12.67 % | 23.11 % | 19.36 % |
| 3 | Promedio últimas 4 | 348.858.334 | 234.034.315 | 177.951.810 | 11.52 % | 21.08 % | 18.35 % |

#### Origen 2022-T4

Empresas evaluadas: 37.

MAE de la variación logarítmica:

| h | Modelo | Activo | Pasivo | Patrimonio | Promedio | n (act/pas/pat) |
|---|---|---:|---:|---:|---:|---|
| 1 | Red elegida | 0.0381 | 0.0925 | 0.0349 | 0.0551 | 36/36/36 |
| 1 | Mejor MLP | 0.0375 | 0.0934 | 0.0341 | 0.0550 | 36/36/36 |
| 1 | Mejor GRU | 0.0381 | 0.0925 | 0.0349 | 0.0551 | 36/36/36 |
| 1 | Naive | 0.0391 | 0.0941 | 0.0320 | 0.0551 | 36/36/36 |
| 1 | Naive estacional | 0.0369 | 0.0949 | 0.0425 | 0.0581 | 36/36/36 |
| 1 | Promedio últimas 4 | 0.0434 | 0.0938 | 0.0387 | 0.0586 | 36/36/36 |
| 2 | Red elegida | 0.0281 | 0.0581 | 0.0319 | 0.0394 | 35/35/35 |
| 2 | Mejor MLP | 0.0300 | 0.0594 | 0.0336 | 0.0410 | 35/35/35 |
| 2 | Mejor GRU | 0.0281 | 0.0581 | 0.0319 | 0.0394 | 35/35/35 |
| 2 | Naive | 0.0308 | 0.0596 | 0.0351 | 0.0418 | 35/35/35 |
| 2 | Naive estacional | 0.0483 | 0.1015 | 0.0363 | 0.0620 | 35/35/35 |
| 2 | Promedio últimas 4 | 0.0332 | 0.0856 | 0.0332 | 0.0507 | 35/35/35 |
| 3 | Red elegida | 0.0354 | 0.1330 | 0.0350 | 0.0678 | 35/35/35 |
| 3 | Mejor MLP | 0.0364 | 0.1322 | 0.0360 | 0.0682 | 35/35/35 |
| 3 | Mejor GRU | 0.0354 | 0.1330 | 0.0350 | 0.0678 | 35/35/35 |
| 3 | Naive | 0.0359 | 0.1343 | 0.0358 | 0.0686 | 35/35/35 |
| 3 | Naive estacional | 0.0435 | 0.1554 | 0.0291 | 0.0760 | 35/35/35 |
| 3 | Promedio últimas 4 | 0.0414 | 0.1635 | 0.0399 | 0.0816 | 35/35/35 |
| 4 | Red elegida | 0.0326 | 0.0672 | 0.0230 | 0.0409 | 35/35/35 |
| 4 | Mejor MLP | 0.0315 | 0.0644 | 0.0247 | 0.0402 | 35/35/35 |
| 4 | Mejor GRU | 0.0326 | 0.0672 | 0.0230 | 0.0409 | 35/35/35 |
| 4 | Naive | 0.0301 | 0.0647 | 0.0265 | 0.0404 | 35/35/35 |
| 4 | Naive estacional | 0.0475 | 0.1482 | 0.0315 | 0.0758 | 35/35/35 |
| 4 | Promedio últimas 4 | 0.0437 | 0.0920 | 0.0292 | 0.0550 | 35/35/35 |

Niveles (MAE en Bs y sMAPE):

| h | Modelo | MAE activo (Bs) | MAE pasivo (Bs) | MAE patrimonio (Bs) | sMAPE act. | sMAPE pas. | sMAPE pat. |
|---|---|---:|---:|---:|---:|---:|---:|
| 1 | Red elegida | 53.345.511 | 59.810.985 | 28.666.230 | 3.81 % | 9.21 % | 3.48 % |
| 1 | Naive | 56.337.639 | 63.987.583 | 24.410.472 | 3.91 % | 9.37 % | 3.20 % |
| 1 | Naive estacional | 64.454.185 | 83.023.260 | 57.055.891 | 3.69 % | 9.46 % | 4.25 % |
| 1 | Promedio últimas 4 | 73.429.487 | 64.365.477 | 53.981.975 | 4.34 % | 9.35 % | 3.87 % |
| 2 | Red elegida | 86.436.415 | 75.317.315 | 50.454.508 | 4.81 % | 10.88 % | 4.81 % |
| 2 | Naive | 92.053.057 | 80.156.057 | 45.294.971 | 5.45 % | 11.60 % | 4.66 % |
| 2 | Naive estacional | 130.679.988 | 146.659.147 | 111.241.056 | 6.74 % | 14.43 % | 5.64 % |
| 2 | Promedio últimas 4 | 113.689.670 | 100.097.346 | 72.803.356 | 5.37 % | 14.54 % | 4.58 % |
| 3 | Red elegida | 100.357.835 | 73.177.082 | 63.386.988 | 5.94 % | 16.34 % | 5.65 % |
| 3 | Naive | 98.911.400 | 79.617.143 | 54.413.829 | 6.74 % | 17.03 % | 5.14 % |
| 3 | Naive estacional | 157.281.572 | 115.634.944 | 116.288.801 | 7.75 % | 20.67 % | 7.16 % |
| 3 | Promedio últimas 4 | 148.444.850 | 128.898.529 | 103.334.699 | 7.37 % | 19.48 % | 5.75 % |
| 4 | Red elegida | 96.610.547 | 77.180.020 | 66.433.901 | 6.14 % | 16.50 % | 5.30 % |
| 4 | Naive | 93.222.722 | 74.978.583 | 67.802.972 | 6.62 % | 16.74 % | 5.63 % |
| 4 | Naive estacional | 168.590.821 | 166.172.694 | 129.360.236 | 9.41 % | 21.50 % | 7.20 % |
| 4 | Promedio últimas 4 | 168.590.821 | 166.172.694 | 129.360.236 | 9.41 % | 21.50 % | 7.20 % |

#### Origen 2023-T4

Empresas evaluadas: 35.

MAE de la variación logarítmica:

| h | Modelo | Activo | Pasivo | Patrimonio | Promedio | n (act/pas/pat) |
|---|---|---:|---:|---:|---:|---|
| 1 | Red elegida | 0.0278 | 0.0666 | 0.0362 | 0.0436 | 33/33/33 |
| 1 | Mejor MLP | 0.0278 | 0.0666 | 0.0362 | 0.0436 | 33/33/33 |
| 1 | Mejor GRU | 0.0285 | 0.0681 | 0.0394 | 0.0453 | 33/33/33 |
| 1 | Naive | 0.0231 | 0.0647 | 0.0387 | 0.0422 | 33/33/33 |
| 1 | Naive estacional | 0.0490 | 0.1005 | 0.0292 | 0.0596 | 33/33/33 |
| 1 | Promedio últimas 4 | 0.0272 | 0.0713 | 0.0421 | 0.0469 | 33/33/33 |
| 2 | Red elegida | 0.0271 | 0.0568 | 0.0288 | 0.0376 | 32/32/32 |
| 2 | Mejor MLP | 0.0271 | 0.0568 | 0.0288 | 0.0376 | 32/32/32 |
| 2 | Mejor GRU | 0.0285 | 0.0600 | 0.0286 | 0.0391 | 32/32/32 |
| 2 | Naive | 0.0246 | 0.0558 | 0.0299 | 0.0368 | 32/32/32 |
| 2 | Naive estacional | 0.0365 | 0.0709 | 0.0397 | 0.0490 | 32/32/32 |
| 2 | Promedio últimas 4 | 0.0325 | 0.0623 | 0.0298 | 0.0415 | 32/32/32 |
| 3 | Red elegida | 0.0416 | 0.0952 | 0.0446 | 0.0605 | 34/34/34 |
| 3 | Mejor MLP | 0.0416 | 0.0952 | 0.0446 | 0.0605 | 34/34/34 |
| 3 | Mejor GRU | 0.0409 | 0.0955 | 0.0453 | 0.0606 | 34/34/34 |
| 3 | Naive | 0.0425 | 0.0972 | 0.0528 | 0.0641 | 34/34/34 |
| 3 | Naive estacional | 0.0532 | 0.1855 | 0.0480 | 0.0956 | 34/34/34 |
| 3 | Promedio últimas 4 | 0.0451 | 0.1271 | 0.0468 | 0.0730 | 34/34/34 |
| 4 | Red elegida | 0.0554 | 0.1384 | 0.0655 | 0.0864 | 35/35/35 |
| 4 | Mejor MLP | 0.0554 | 0.1384 | 0.0655 | 0.0864 | 35/35/35 |
| 4 | Mejor GRU | 0.0576 | 0.1404 | 0.0646 | 0.0875 | 35/35/35 |
| 4 | Naive | 0.0588 | 0.1399 | 0.0695 | 0.0894 | 35/35/35 |
| 4 | Naive estacional | 0.0647 | 0.1482 | 0.0700 | 0.0943 | 35/35/35 |
| 4 | Promedio últimas 4 | 0.0532 | 0.1229 | 0.0698 | 0.0820 | 35/35/35 |

Niveles (MAE en Bs y sMAPE):

| h | Modelo | MAE activo (Bs) | MAE pasivo (Bs) | MAE patrimonio (Bs) | sMAPE act. | sMAPE pas. | sMAPE pat. |
|---|---|---:|---:|---:|---:|---:|---:|
| 1 | Red elegida | 54.243.747 | 47.449.445 | 40.413.115 | 2.78 % | 6.65 % | 3.62 % |
| 1 | Naive | 43.973.584 | 44.467.573 | 44.678.040 | 2.30 % | 6.46 % | 3.87 % |
| 1 | Naive estacional | 88.253.946 | 68.843.636 | 32.873.863 | 4.90 % | 9.99 % | 2.91 % |
| 1 | Promedio últimas 4 | 49.050.803 | 45.008.176 | 46.594.044 | 2.72 % | 7.12 % | 4.21 % |
| 2 | Red elegida | 93.294.871 | 55.718.641 | 78.736.998 | 4.27 % | 9.73 % | 4.87 % |
| 2 | Naive | 80.880.136 | 56.026.422 | 74.604.768 | 3.45 % | 10.23 % | 4.70 % |
| 2 | Naive estacional | 136.387.355 | 93.751.366 | 97.521.650 | 6.65 % | 14.30 % | 5.23 % |
| 2 | Promedio últimas 4 | 102.379.423 | 54.297.074 | 95.764.947 | 4.72 % | 12.29 % | 5.75 % |
| 3 | Red elegida | 183.546.667 | 60.622.530 | 171.310.086 | 6.53 % | 14.80 % | 6.87 % |
| 3 | Naive | 178.101.299 | 59.386.005 | 174.963.488 | 6.21 % | 14.55 % | 7.11 % |
| 3 | Naive estacional | 215.507.960 | 112.521.440 | 176.459.610 | 9.12 % | 22.64 % | 7.44 % |
| 3 | Promedio últimas 4 | 185.272.222 | 81.167.324 | 178.559.511 | 7.59 % | 20.01 % | 7.24 % |
| 4 | Red elegida | 303.705.175 | 138.515.897 | 210.462.388 | 9.68 % | 15.90 % | 9.25 % |
| 4 | Naive | 304.930.559 | 138.350.383 | 209.588.261 | 10.06 % | 15.70 % | 9.90 % |
| 4 | Naive estacional | 318.359.945 | 142.851.890 | 220.251.057 | 10.90 % | 23.26 % | 10.54 % |
| 4 | Promedio últimas 4 | 318.359.945 | 142.851.890 | 220.251.057 | 10.90 % | 23.26 % | 10.54 % |

#### Origen 2024-T4

Empresas evaluadas: 36.

MAE de la variación logarítmica:

| h | Modelo | Activo | Pasivo | Patrimonio | Promedio | n (act/pas/pat) |
|---|---|---:|---:|---:|---:|---|
| 1 | Red elegida | 0.0379 | 0.0640 | 0.0502 | 0.0507 | 36/36/36 |
| 1 | Mejor MLP | 0.0391 | 0.0680 | 0.0493 | 0.0522 | 36/36/36 |
| 1 | Mejor GRU | 0.0379 | 0.0640 | 0.0502 | 0.0507 | 36/36/36 |
| 1 | Naive | 0.0395 | 0.0666 | 0.0516 | 0.0526 | 36/36/36 |
| 1 | Naive estacional | 0.0491 | 0.0928 | 0.0585 | 0.0668 | 36/36/36 |
| 1 | Promedio últimas 4 | 0.0576 | 0.0941 | 0.0613 | 0.0710 | 36/36/36 |
| 2 | Red elegida | 0.0560 | 0.1031 | 0.0434 | 0.0675 | 36/36/36 |
| 2 | Mejor MLP | 0.0534 | 0.0992 | 0.0420 | 0.0649 | 36/36/36 |
| 2 | Mejor GRU | 0.0560 | 0.1031 | 0.0434 | 0.0675 | 36/36/36 |
| 2 | Naive | 0.0604 | 0.1084 | 0.0492 | 0.0727 | 36/36/36 |
| 2 | Naive estacional | 0.0489 | 0.0990 | 0.0517 | 0.0666 | 36/36/36 |
| 2 | Promedio últimas 4 | 0.0613 | 0.1082 | 0.0483 | 0.0726 | 36/36/36 |
| 3 | Red elegida | 0.0321 | 0.0586 | 0.0355 | 0.0421 | 36/36/36 |
| 3 | Mejor MLP | 0.0311 | 0.0562 | 0.0336 | 0.0403 | 36/36/36 |
| 3 | Mejor GRU | 0.0321 | 0.0586 | 0.0355 | 0.0421 | 36/36/36 |
| 3 | Naive | 0.0341 | 0.0583 | 0.0423 | 0.0449 | 36/36/36 |
| 3 | Naive estacional | 0.0475 | 0.0922 | 0.0419 | 0.0605 | 36/36/36 |
| 3 | Promedio últimas 4 | 0.0408 | 0.0730 | 0.0457 | 0.0532 | 36/36/36 |
| 4 | Red elegida | 0.0378 | 0.0605 | 0.0436 | 0.0473 | 35/35/35 |
| 4 | Mejor MLP | 0.0397 | 0.0647 | 0.0433 | 0.0493 | 35/35/35 |
| 4 | Mejor GRU | 0.0378 | 0.0605 | 0.0436 | 0.0473 | 35/35/35 |
| 4 | Naive | 0.0399 | 0.0591 | 0.0508 | 0.0499 | 35/35/35 |
| 4 | Naive estacional | 0.0666 | 0.1114 | 0.0807 | 0.0862 | 35/35/35 |
| 4 | Promedio últimas 4 | 0.0417 | 0.0641 | 0.0522 | 0.0527 | 35/35/35 |

Niveles (MAE en Bs y sMAPE):

| h | Modelo | MAE activo (Bs) | MAE pasivo (Bs) | MAE patrimonio (Bs) | sMAPE act. | sMAPE pas. | sMAPE pat. |
|---|---|---:|---:|---:|---:|---:|---:|
| 1 | Red elegida | 73.763.768 | 63.988.807 | 56.701.873 | 3.76 % | 6.38 % | 4.93 % |
| 1 | Naive | 81.341.349 | 71.607.102 | 57.068.286 | 3.90 % | 6.64 % | 5.06 % |
| 1 | Naive estacional | 98.337.509 | 78.623.890 | 73.021.794 | 4.86 % | 9.24 % | 5.76 % |
| 1 | Promedio últimas 4 | 119.044.409 | 94.851.139 | 60.232.599 | 5.65 % | 9.33 % | 5.91 % |
| 2 | Red elegida | 178.588.494 | 128.616.822 | 72.035.361 | 7.12 % | 10.57 % | 6.66 % |
| 2 | Naive | 182.525.286 | 134.984.581 | 71.469.731 | 7.63 % | 11.34 % | 7.01 % |
| 2 | Naive estacional | 161.246.581 | 133.411.520 | 74.911.746 | 7.32 % | 10.62 % | 7.48 % |
| 2 | Promedio últimas 4 | 218.061.630 | 152.534.165 | 87.348.636 | 9.70 % | 13.95 % | 7.79 % |
| 3 | Red elegida | 181.560.956 | 136.701.425 | 73.726.308 | 8.40 % | 12.70 % | 7.78 % |
| 3 | Naive | 195.104.394 | 140.751.620 | 76.725.101 | 9.35 % | 13.00 % | 9.16 % |
| 3 | Naive estacional | 241.165.967 | 161.138.641 | 142.969.124 | 10.74 % | 16.69 % | 9.29 % |
| 3 | Promedio últimas 4 | 261.638.615 | 179.798.998 | 128.086.048 | 11.80 % | 17.77 % | 9.89 % |
| 4 | Red elegida | 235.180.805 | 157.215.253 | 106.196.079 | 10.76 % | 15.55 % | 10.15 % |
| 4 | Naive | 257.390.412 | 166.668.196 | 114.322.900 | 12.11 % | 16.42 % | 12.60 % |
| 4 | Naive estacional | 300.222.061 | 203.449.606 | 149.552.143 | 14.61 % | 19.89 % | 13.27 % |
| 4 | Promedio últimas 4 | 300.222.061 | 203.449.606 | 149.552.143 | 14.61 % | 19.89 % | 13.27 % |

### 4.3 Cobertura de la banda 10–90 % en la prueba (nominal 80 %)

| Origen | h | Activo | Pasivo | Patrimonio |
|---|---|---:|---:|---:|
| 2025-T4 | 1 | 76 % | 85 % | 63 % |
| 2025-T4 | 2 | 60 % | 71 % | 62 % |
| 2025-T4 | 3 | 63 % | 71 % | 49 % |
| 2022-T4 | 1 | 67 % | 72 % | 69 % |
| 2022-T4 | 2 | 71 % | 83 % | 77 % |
| 2022-T4 | 3 | 83 % | 86 % | 80 % |
| 2022-T4 | 4 | 81 % | 81 % | 89 % |
| 2023-T4 | 1 | 76 % | 79 % | 73 % |
| 2023-T4 | 2 | 76 % | 74 % | 71 % |
| 2023-T4 | 3 | 71 % | 71 % | 80 % |
| 2023-T4 | 4 | 71 % | 63 % | 71 % |
| 2024-T4 | 1 | 81 % | 83 % | 83 % |
| 2024-T4 | 2 | 75 % | 83 % | 86 % |
| 2024-T4 | 3 | 81 % | 78 % | 72 % |
| 2024-T4 | 4 | 74 % | 80 % | 57 % |

## 5. Gráficos: predicho vs. real (origen 2025-T4)

Nivel en millones de Bs. Línea negra: real; azul: red con su banda 10–90 %; naranja punteada: la mejor referencia del origen principal (Naive). La línea vertical marca el origen.

![proyeccion_DIN](img/proyeccion_DIN.png)

![proyeccion_IEL](img/proyeccion_IEL.png)

![proyeccion_TDE](img/proyeccion_TDE.png)

![proyeccion_TCB](img/proyeccion_TCB.png)

## 6. Limitaciones

- **Series cortas:** como máximo ~50 trimestres por empresa y 52 empresas. Una red global aprovecha todas, pero el volumen sigue siendo chico para una red neuronal; por eso se usó una búsqueda pequeña y ensambles.
- **Muestra de evaluación chica:** cada origen evalúa entre 35 y 42 empresas por horizonte. Diferencias de milésimas en el MAE pueden no ser significativas.
- **Variaciones ruidosas en bases chicas:** el pasivo de algunas empresas es muy pequeño frente al activo (p. ej. VAH), y su variación logarítmica salta mucho sin que sea un error contable. Esas observaciones dominan el MAE del pasivo.
- **Acumulación del error:** los niveles a h > 1 acumulan el error de cada paso; las bandas se ensanchan y, para h = 4, se estiman con pocos residuos.
- **Bandas angostas:** la cobertura media de la banda 10–90 % en la prueba fue 74 % (nominal 80 %). Los residuos de un solo año de validación interna no capturan bien la dispersión de otros años; las bandas deben leerse como orientativas.
- **Sin variables exógenas:** la red solo ve la historia de las 3 variables, el trimestre y el sector. No conoce inflación, tipo de cambio, emisiones de deuda ni eventos de cada empresa, que explican buena parte de los saltos.
- **Empresas fuera de la evaluación:** las que no tienen 6 variaciones seguidas hasta el origen (series que empiezan tarde o con huecos recientes) no se evalúan. AGU y MSC no se evalúan en 2026 por regla.
- **2026-T4 no publicado:** el backtesting principal cubre h = 1..3.
- **Modelo guardado:** es el reentrenado con datos ≤ 2025-T4 (el del backtesting principal). Para producción convendría reentrenarlo con datos hasta 2026-T3.

## 7. Reproducción

```
cd backend
venv/Scripts/python.exe -m pip install -r requirements/ml.txt
venv/Scripts/python.exe manage.py entrenar_proyeccion                 # extrae el snapshot de la BD (solo lectura) y corre todo
venv/Scripts/python.exe manage.py entrenar_proyeccion --desde-snapshot  # usa el snapshot existente, sin la BD
```

Artefactos en `backend/ml_models/proyeccion/v1/`: `pesos.pt`, `escalador.json`, `config.json`, `metricas.json` y `predicciones_backtesting.csv`. Duración de esta corrida: 4.7 minutos en CPU.
