# Criterio de aceptación de la red neuronal de proyección

> Fijado el 06/12/2026, **antes de entrenar cualquier modelo**. No se modifica después de ver resultados.

## Qué se pronostica

- **Variables:** activo total, pasivo total y patrimonio total (saldos trimestrales, en miles de Bs).
- **Objetivo:** variación logarítmica trimestral, `log(x_t / x_{t-1})`.

## Datos

- **Universo:** empresas del sector real del sistema.
  - Se excluyen BIT (titularizadora) y CJN (cooperativa).
  - AGU y MSC se usan para entrenar, pero no se evalúan en 2026.
- **Reportes que entran:** solo los que están en estado `PROCESADO`. Los que están en `REVISION`, en `ERROR` o faltan cuentan como huecos de la serie.
- **Ventanas:** no cruzan huecos y no se rellenan datos.
- **Escalado:** se ajusta solo con el conjunto de entrenamiento.

## Validación

- **Backtesting principal:** con origen en 2025-T4, se predicen 2026-T1, T2 y T3 (horizontes 1, 2 y 3) y se comparan con los valores reales.
- **Robustez:** se repite con orígenes en 2022-T4, 2023-T4 y 2024-T4, prediciendo los 4 trimestres siguientes a cada uno.
- **Selección del modelo:** se elige con una validación interna (los trimestres anteriores a cada origen), nunca con el resultado de la prueba.
- **Modelos de referencia:**
  - naive: el último valor observado;
  - naive estacional: el mismo trimestre del año anterior;
  - promedio de las últimas 4 variaciones.
- **Métricas**, por horizonte y por variable:
  - MAE de la variación logarítmica;
  - MAE en Bs de los niveles;
  - sMAPE de los niveles.
  - No se usa MAPE.

## Criterio

La red se considera **útil** si mejora el **MAE de la variación en el horizonte 1** frente a la **mejor referencia**, en:

1. el backtesting principal (origen 2025-T4), **y**
2. la mayoría de los orígenes de robustez (al menos 2 de 3).

La comparación se hace sobre el promedio de las tres variables. Si no cumple, se informa tal cual, sin cambiar el criterio.
