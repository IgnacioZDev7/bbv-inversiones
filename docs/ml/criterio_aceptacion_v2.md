# Criterio de aceptación 2 — red neuronal de proyección v2

> Commiteado el 06/12/2026, antes de entrenar la red v2.

Criterio 2, fijado DESPUÉS de conocer el experimento 1 (se declara así). Métrica: MAE de la variación logarítmica, promedio de las 3 variables y de los horizontes 1..3 en el origen 2025-T4 y 1..4 en los orígenes 2022-T4, 2023-T4 y 2024-T4. La red v2 se acepta si: (a) mejora a la mejor referencia en el origen 2025-T4; (b) mejora en al menos 2 de los 3 orígenes de robustez; y (c) la mejora es estadísticamente significativa: bootstrap pareado por empresa sobre todos los orígenes juntos, con el IC 95 % de la diferencia de MAE (red − mejor referencia) completamente debajo de 0. Si no cumple, se informa tal cual.

## Precisiones operativas (fijadas junto con el criterio)

- **"Mejor referencia":** en cada origen, la que tenga el menor MAE con esta misma métrica (naive, naive estacional o promedio de las últimas 4 variaciones), elegida sobre los mismos pares (empresa, trimestre, variable) que se usan para evaluar la red.
- **Bootstrap pareado por empresa:**
  1. Se remuestrean empresas con reposición, y cada empresa arrastra todos sus pares de todos los orígenes.
  2. En cada réplica se recalcula MAE(red) − MAE(mejor referencia de cada origen) sobre el conjunto agregado.
  3. Se hacen 10.000 réplicas con semilla fija, y el IC 95 % sale de los percentiles 2,5 y 97,5.
- **Experimento 1:** se evalúa con esta misma métrica y esta misma prueba, solo para comparar. Su veredicto oficial sigue siendo el del criterio 1 (`criterio_aceptacion.md`).
