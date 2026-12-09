# Normalización (3FN) y desnormalizaciones deliberadas

El esquema está en tercera forma normal salvo los puntos de abajo. Cada uno es
una decisión consciente: se guarda un dato derivado o una copia porque se
necesita conservar **lo que el sistema dijo en ese momento**, o porque el dato
es un documento semiestructurado que no se consulta por columnas.

## Desnormalizaciones justificadas

### Snapshot de score, clasificación y recomendación

`IndicadorFinanciero.score_financiero`, `clasificacion_riesgo` y
`recomendacion` (apps/analytics/models.py) se pueden recalcular a partir de los
`ValorIndicador` del reporte. Lo mismo pasa con `RecomendacionIA.recomendacion`
y `score`. Se guardan como instantánea porque:

- las reglas de puntuación cambian con el tiempo; recalcular reescribiría
  recomendaciones que el usuario ya vio;
- el dashboard y los listados los leen sin recorrer todos los valores.

Fuente de verdad: los `ValorIndicador`. La instantánea se regenera con
`POST /api/indicadores/recalcular/`.

### `ReporteFinanciero.datos_extraidos_json`

Salida cruda del parser del PDF. Las cuentas normalizadas viven en
`CuentaReporte` (una fila por código); el JSON se conserva para auditar y
depurar el parser (qué leyó exactamente) y para reprocesar sin volver a
descargar el PDF. No se consulta por campos.

### Bitácora: `usuario_nombre`, `valor_anterior`, `valor_nuevo`

`BitacoraSistema.usuario_nombre` copia el username aunque exista la FK
`usuario`: la bitácora es inmutable y debe seguir identificando al autor aunque
el usuario se elimine (la FK queda en nulo). `valor_anterior` y `valor_nuevo`
son JSON porque registran cambios de cualquier tabla con estructura distinta;
una tabla por modelo auditado no aportaría nada a un registro que solo se lee.

### `VersionModeloProyeccion`

`metricas`, `escalador`, `config`, `bandas`, `proyecciones` y `validacion` son
JSON. Cada versión del modelo es un artefacto inmutable: se guarda completa
para reproducir lo que se mostró con esa versión y compararla con otras. Sus
estructuras cambian entre versiones del pipeline (v1, v2), así que
normalizarlas obligaría a migrar el esquema en cada cambio de modelo.

### `SimulacionFinanciera`

Tabla histórica: la función de simulación se retiró y nadie escribe en ella.
`parametros` y `resultado` en JSON eran la entrada y salida libre del
simulador. Se mantiene para no perder registros anteriores.

## Qué se corregiría en una versión futura

- **`IndicadorFinanciero.fecha_calculo`**: con `auto_now=True` es idéntica a
  `updated_at`. Sobra una de las dos.
- **`ArchivoProcesado`** (apps/ingestion): repite `nombre_archivo`,
  `ruta_archivo` y `hash_archivo` que ya están en `ReporteFinanciero`. Hay que
  elegir un solo lugar (lo natural: `ArchivoProcesado`, uno a muchos, si se
  quieren conservar varias versiones del PDF).
- **`Usuario.activo` frente a `is_active`**: `AbstractUser` ya trae
  `is_active`. Dos banderas para lo mismo pueden divergir; debería quedar solo
  `is_active`.
- **`ReporteFinanciero.tipo_periodo`**: se deriva de `trimestre` (nulo → ANUAL,
  1 a 4 → TRIMESTRAL). Debería calcularse o validarse con un `CheckConstraint`.
- **Reportes ANUAL duplicables**: `unique_together = (empresa, gestion,
  trimestre)` no impide dos reportes anuales de la misma gestión, porque en SQL
  `NULL` no es igual a `NULL`. Falta un `UniqueConstraint(fields=[empresa,
  gestion], condition=Q(trimestre__isnull=True))`.
- **`ProcesoCarga.empresa`**: cuando el proceso tiene `reporte`, la empresa se
  deduce de `reporte.empresa` (dependencia transitiva). Se mantiene porque hay
  procesos sin reporte, pero debería validarse que coincidan o dejarla solo
  para esos casos.
- **`CuentaReporte.nombre`**: el nombre de la cuenta depende del `codigo` del
  plan de cuentas, no del reporte. Debería existir un catálogo de cuentas
  (`codigo` → `nombre`) y que `CuentaReporte` guarde solo el código y el valor.
