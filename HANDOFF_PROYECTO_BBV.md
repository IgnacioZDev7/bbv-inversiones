# Handoff — Proyecto de grado: Sistema de Análisis Financiero BBV

> Contexto para continuar el trabajo en una sesión nueva vinculada a la carpeta del proyecto.
> Léelo completo antes de tocar código.

## Estado de CORRECCIONES_RONDA3 (9/12/2026) — leer primero

Rama `feat/pipeline-v2`; cada push despliega en Railway, así que solo se pushea lo que compila y pasa los tests. Orden pedido: 0 → P0 → P1 → P3 → P2. Usuarios demo locales: `crear_usuarios_demo --password <clave>`.

- **Hecho y pusheado:**
  - **0 (despliegue).** Dependencias de producción, `DATABASE_URL`, whitenoise, `MEDIA_ROOT`/`BACKUPS_DIR` y pipeline en segundo plano con cancelación; detalle en el README.
  - **P0-1.** Pipeline en el frontend con grilla de periodos, avance por etapa y cancelación inmediata.
  - **P0-2.** Fecha "Creado" en Usuarios.
  - **P0-3.** Reportes sin DELETE en la API (405) y sin papelera.
  - **P0-4.** Comparativa sectorial en dos paneles, formato es-BO, empresas sin datos excluidas.
  - **P0-5.** Bienvenida centrada.
  - **5b.** Sin antetítulo de rol.
  - **P0-6.** KPI del inversionista con `empresas_procesadas`.
  - **P0-7.** `/api/perfiles-inversion/` con percentil sectorial, categorías informativas y aviso.
  - **7b.** Modal de hallazgos.
  - **Bugs extra:**
    - el regex del login rechazaba cualquier correo con "s";
    - con frontend y API en el mismo origen, la cookie de sesión hacía que DRF exigiera CSRF en el login. Se quitó `SessionAuthentication` de DRF; la sesión de Django sigue abriéndose para la bitácora.
- **Pendiente:** P1 (8–16), P3 (asistente de 4 pasos) y P2 (17–22).

## 0. Contexto y reglas de trabajo

- **Estudiante:** Ignacio Russel Zarate Jamachi, Ingeniería de Sistemas, UNIFRANZ La Paz.
- **Proyecto:** Sistema web de análisis financiero de estados financieros históricos de empresas de la Bolsa Boliviana de Valores (BBV).
  - Caso de estudio: GEDECON S.R.L.
  - Stack: Django + DRF, React + TypeScript + Vite + Tailwind (TailAdmin), PostgreSQL, Pandas/NumPy/Scikit-Learn.
  - Seguridad actual: Google OAuth + JWT.
  - Roles: Administrador, Analista, Auditor, Inversionista.
- **Fechas:** defensa el **sábado 12/12/2026**. Documento y software listos a más tardar el **miércoles 9/12 en la noche**.
  - La directora exige el sistema **desplegado** (no local) para la defensa.
- **Cómo responder:** en español. Crítico, honesto y directo. No inventar datos ni cifras: si algo no existe o no se midió, se dice. Siempre proponer la mejor alternativa y justificarla.
- **Disponibilidad:** Ignacio terminó su pasantía y puede trabajar de noche si hace falta.

## 1. Decisiones acordadas (no rediscutir)

### 1.1 IA: de SVM a red neuronal de pronóstico

- **Situación actual:**
  - Hay un módulo "Simulador IA": empresa + capital + horizonte + escenario (conservador/base/optimista), resuelto con SVM.
  - La confianza del SVM es de 64–74 % y Ignacio la considera mal planteada.
- **Nuevo enfoque** (pedido del asesor y del Lic. Rodrigo Avalos, experto entrevistado):
  - **Pronóstico de series de tiempo de la VARIACIÓN trimestral (%)** de activo, pasivo y patrimonio. Avalos: "no me interesa cuánto va a valer, me importa cuánto va a variar".
  - **Sin datos ficticios ni data augmentation:** se usan los ~2.000 registros reales (2013–2026).
  - **Backtesting:** entrenar hasta 2025-T4 y predecir los trimestres de 2026 para comparar con lo real.
    - 2026-T4 aún no está publicado: comparar T1–T3 y decirlo explícitamente.
  - **Modelo GLOBAL:** ventanas deslizantes de todas las empresas o de un sector. Una red por empresa no, porque las series son cortas y se sobreajusta.
  - **Comparar contra modelos simples:** naive (= último trimestre) y naive estacional (= mismo trimestre del año anterior). Si la red no gana, decirlo.
  - **Validación:**
    - División cronológica, sin barajar.
    - Normalización ajustada solo con los datos de entrenamiento (sin fuga de información).
  - **Métricas:** MAE, RMSE, MAPE/sMAPE. Fijar el umbral de aceptación (p. ej. MAPE < 10–15 %) ANTES de entrenar.
  - **Horizonte máximo: 12 trimestres (3 años)**, con banda de incertidumbre que se ensancha.
    - No ofrecer 2030/2035: el error se acumula y sería inventar.
  - **Arquitectura candidata:** MLP con ventanas de rezagos y/o LSTM/GRU.
    - Entrena en minutos en CPU/Colab; RunPod (8–9 USD disponibles) solo si hace falta.
- **Nuevo módulo "Proyección financiera"** (reemplaza al simulador):
  1. Se elige empresa o sector y la variable.
  2. **Panel de validación:** predicho vs. real en 2026, con el error por trimestre.
  3. **Proyección:** hasta 12 trimestres con banda. Los escenarios conservador/base/optimista = límite inferior/medio/superior de la banda.
  4. Aviso visible a partir del 2.º año.
- **Reentrenamiento por versiones (champion/challenger):**
  1. Botón de administrador "Reentrenar modelo" (o tarea programada).
  2. Entrena una versión nueva y la evalúa en los últimos trimestres reales.
  3. Se activa solo si su error ≤ el de la versión actual.
  4. Historial de versiones: fecha, métricas, quién la activó.
  5. Solo se entrena con datos **validados**.

### 1.2 Indicadores financieros (material del Lic. Avalos)

- **DuPont:** Margen = UN/Ventas; Rotación = Ventas/Activos; Apalancamiento = Activos/Patrimonio; ROE = Margen × Rotación × Apalancamiento.
- **Liquidez:**
  - Corriente = AC/PC
  - Prueba ácida = (AC − Inventario)/PC
  - Inmediata = Efectivo/PC
  - Capital de trabajo = AC − PC
- **Endeudamiento:**
  - Total = PT/AT
  - Con terceros = PT/Patrimonio
  - Financiero = Deuda bancaria/AT
  - Cobertura de intereses = Utilidad operativa/Gastos financieros
  - Largo plazo = Pasivo no corriente/Patrimonio
- **Gestión:**
  - Rotación de activos totales y fijos
  - Rotación de inventarios y días de inventario (360/rot)
  - Rotación de cuentas por cobrar y días de cobro
  - Rotación de cuentas por pagar y días de pago
- **Rentabilidad:** ROE = UN/Patrimonio; ROA = UN/AT; ROI.
- **VPP = Patrimonio total ÷ acciones emitidas.** Ejemplo: Entel 2016 = 8.840.618.606 / 12.808.988 = Bs 690,19.
  - Los PDF trimestrales NO traen el número de acciones.
  - Agregar el campo "acciones emitidas" por empresa/periodo, cargado por el administrador con su fuente (documento y fecha) y auditado.
  - Si falta el dato, mostrar "VPP no disponible", no inventarlo.
  - Fuente probable: nota de capital de los estados financieros auditados, memoria anual o prospectos de la BBV. Si solo hay capital, acciones = capital pagado / valor nominal.
  - Ignacio enviará el material adicional de Avalos.
- **Solo implementar los indicadores cuyos rubros extrae el pipeline.** Ignacio dijo que el extractor toma "subrayados y totales". Verificar en el código; si falta un rubro, agregarlo al extractor o excluir el indicador.
- **Conexión con la IA:** VPP proyectado y DuPont proyectado a partir del activo, pasivo y patrimonio proyectados.

### 1.3 Pipeline con validación humana (asistente de 5 pasos)

Flujo actual: búsqueda de PDF por URL (38–40 patrones por empresa: código, abreviación, fecha, mes) → descarga y almacenamiento por código → PDF a CSV → limpieza (solo totales/subrayados) → base de datos → gráficas.

Nuevo asistente:
1. **Búsqueda:** lista de PDF encontrados; el usuario selecciona.
2. **Descarga:** estado por archivo.
3. **Revisión en pantalla dividida:** PDF a la izquierda, tabla extraída editable a la derecha, celdas sospechosas marcadas.
4. **Validar, corregir o descartar** cada reporte.
5. **Guardar en la base de datos** solo lo validado. Cada corrección va a la auditoría (quién, cuándo, valor anterior y nuevo).

**Validación automática:**
- Ecuación contable: |Activo − (Pasivo + Patrimonio)| ≤ tolerancia.
- Variación atípica: más de ±50 % respecto del trimestre anterior.
- Lo que pasa los controles se aprueba en bloque; lo dudoso va a revisión.

### 1.4 Administración (observaciones de la Ing. Adima)

- **Auditoría completa de altas, bajas y modificaciones:** usuario, fecha y hora, tabla, registro, acción, valor anterior y nuevo. Con búsqueda y filtros.
- **Plan de análisis:**
  - Por sector, con empresas, rango de fechas, meta diaria, responsable y estado (pendiente / en curso / terminado).
  - **Vista calendario** ("hoy toca analizar esto"). Tablero Kanban como vista opcional.
- **Reporte de clasificación** (bien / en observación / en riesgo):
  - Basado en **reglas** sobre los indicadores, transparente y defendible.
  - Respalda la planificación.
  - Aplicado a los valores proyectados = "clasificación proyectada".
- **Análisis exploratorio de datos** (aporte de ingeniería que pidió Adima):
  - Registros por sector y por año, faltantes, valores atípicos, correlaciones, tendencias por sector.
  - Va en el documento y, si es posible, también como vista en el sistema.

### 1.5 Notificaciones

- **Imprescindible:** tabla de notificaciones en la base de datos + campana con contador (también cubre el componente de notificaciones del Ing. Gabriel, Programación Gráfica).
- **Eventos:**
  - Se validó un reporte nuevo de una empresa seguida.
  - Una empresa cambió de clasificación (p. ej. pasó a riesgo).
  - Hay una proyección nueva después de reentrenar.
- **Pusher:** opcional, al final, solo como transporte en tiempo real.

### 1.6 Seguridad (revisar contra OWASP Top 10)

- HTTPS; `DEBUG=False`; `ALLOWED_HOSTS`; CORS restringido; CSRF.
- Secretos en variables de entorno.
- JWT con expiración corta, rotación del token de actualización y lista negra al cerrar sesión.
- Permisos en cada endpoint, incluido evitar IDOR.
- Límite de peticiones en el inicio de sesión y la predicción.
- Sin SQL crudo fuera del ORM.
- Validación de archivos subidos.
- Cabeceras de seguridad.
- Revisión de dependencias con pip-audit y npm audit.
- Para la defensa: las contraseñas se protegen con **hash**, no cifrado. Los datos financieros son públicos: lo que se protege es su **integridad** (validación y auditoría), no su confidencialidad.

### 1.7 Despliegue (Render/Railway; empezar el LUNES, en paralelo)

- Django + gunicorn, PostgreSQL administrado, frontend como sitio estático.
- **Riesgos:**
  - Disco efímero: PDF y modelo en volumen persistente o almacenamiento externo.
  - Arranque en frío: plan pagado mínimo o despertar el servidor antes de presentar.
  - El sitio de la BBV puede bloquear peticiones desde la nube: probarlo pronto.

### 1.8 Hallazgos posteriores (5/12/2026, noche)

- **Git:** commit `fcd33d4` hecho en la rama `qa-agent-experimental`. `core.autocrlf=true` configurado solo en este repo. Antes de desplegar, confirmar con Ignacio si se trabaja en esta rama o se une a `main`.
- **Respaldos:** ya existen (`backup_db` y pantalla de gestión). Hay que probarlos antes de la defensa.
- **Formato de los PDF de la BBV** (ejemplo: Droguería INTI, Balance General al 30/09/2026, `BG_DIN_2_30SEP2026.pdf`):
  - Cifras **en miles de bolivianos**: verificar que el sistema guarde todo en la misma unidad.
  - Trae **detalle por cuenta con código**: 1010000 Disponibilidades, 1050000 Inventarios, 1030000 Cuentas por cobrar CP, 2020000 Deudas bancarias CP, 2100000 Deudas bancarias LP, 3010000 Capital Pagado, 3090000 Resultados de la Gestión, etc.
  - Con eso se pueden calcular prueba ácida, liquidez inmediata, endeudamiento financiero y de largo plazo.
  - "Resultados de la Gestión" es **acumulado desde el inicio del año fiscal**, no trimestral. Para un ROE trimestral hay que conocer el mes de cierre de cada empresa (varía en Bolivia según el tipo de empresa; no asumirlo) y desacumular o anualizar.
  - Caso real para el validador: "Cuentas por Cobrar a Largo Plazo = −12.457,96" (activo negativo). Debe marcarse para revisión, no descartarse.
  - La ecuación contable cuadra con diferencia de redondeo (0,01).
- **VPP (decisión):** acciones emitidas = **Capital Pagado ÷ valor nominal**. VPP = Total Patrimonio ÷ acciones emitidas.
  - Verificado con Entel: 12.808.988 × Bs 100 = Bs 1.280.898.800; VPP 2014–2017 = 562,01 / 627,00 / 690,19 / 755,10.
  - El valor nominal NO está en el PDF: campo por empresa cargado por el administrador, con su fuente.
  - Implementar el mecanismo con baja prioridad. Si para el miércoles no se consigue el valor nominal de las empresas, ocultar el indicador.
  - Ignacio consultará el lunes al Lic. Avalos la fórmula y la fuente del valor nominal.
- **DuPont: PENDIENTE.** Necesita ventas, que están en el Estado de Resultados, no en el Balance General.
  - Verificar en el diagnóstico si el sistema descarga el Estado de Resultados.
  - Si no lo descarga, esperar la respuesta de Avalos el lunes; si no hay solución, se excluye y se explica en el documento.

### 1.9 Pipeline v2 y datos (6/12/2026)

- **Puntos seguros:**
  - Etiqueta `v1-pre-defensa` sobre `fcd33d4`, subida a origin junto con la rama `qa-agent-experimental`.
  - Respaldo completo de PostgreSQL (`pg_dump -Fc`) en `C:\Users\Ignacio\respaldos_bbv\bbv_bbv_inversiones_20261206_001334.dump` (888.241 bytes, 38 tablas con datos). Se restaura con `pg_restore`.
- **Rama de trabajo:** `feat/pipeline-v2`, que sale de `fcd33d4`. Se hace un commit al final de cada punto.
- **Parser y pipeline (commit `05fca08`):**
  - Conserva el signo negativo, tanto `-x` como `(x)`.
  - Extrae **todas** las cuentas con código al modelo nuevo `CuentaReporte` (tabla `cuenta_reporte`). Los 7 totales siguen en `datos_extraidos_json`, con una lista `observaciones`.
  - Rechaza el PDF si la fecha del encabezado ("al DD de MES de AAAA") no coincide con el trimestre pedido. El descargador ya no prueba fechas de otros trimestres.
  - Guarda la unidad (`ReporteFinanciero.unidad = MILES_BS`). Los valores siguen en miles de Bs, sin convertir.
  - Los activos negativos generan una observación, no un rechazo.
  - `recalcular` ya no borra los `TOTAL_*` y usa los mismos códigos que el pipeline (`services/analytics/codigos_indicadores.py`).
  - Se agregó `unique_together (empresa, gestion, trimestre)` en `ReporteFinanciero`.
  - Pasivo y patrimonio con signo negativo en origen (caso MSC 2025-T3): se invierte el signo del total y se deja una observación.
  - **Ojo:** los códigos de cuenta cambian de longitud según la época (3, 4, 5 y 7 dígitos). Para calcular indicadores que usan cuentas puntuales (prueba ácida, endeudamiento financiero, VPP) hace falta una **tabla de equivalencias** entre esquemas de códigos. No se pueden comparar directamente.
- **Estado de Resultados (verificado, NO integrado):** la BBV lo publica con el mismo patrón que el Balance General, cambiando `BG` por `ER`:
  - Formato nuevo: `ER_{COD}_2_{DDMMM}{AAAA}.pdf`.
  - Formato histórico: `{AAAA}{MM}_{COD}_EEFF_ER.PDF`. Probado con DIN 2026-T3, 2018-T4 y 2022-T2.
  - Viene en miles de Bs, es acumulado del año fiscal y trae cuentas con código (5010000 Ingresos Operativos, 4010000 Costos, 4080000 Gastos Financieros).
  - Los signos de las cuentas son inconsistentes en origen (Gastos Administrativos +, Comercialización −): hay que usar los subtotales.
  - El Resultado Neto coincide con la cuenta 3090000 del Balance General, lo que sirve de validación cruzada.
  - Gastos financieros puede ser 0, así que la cobertura de intereses puede dividir por cero.
  - Con esto **DuPont deja de estar bloqueado**: se decide integrarlo después.
- **Universo de emisores (para la evaluación económica, que suponía 100):**
  - Fuente: BBV, `participantes-del-mercado`, EEFF trimestrales de 2025-T4 a 2026-T3.
  - **99** emisores publican trimestrales.
  - **80** son no bancarios: se excluyen 14 bancos, 4 IFD y 1 cooperativa.
  - **50** son del sector real, y el sistema ya los tiene todos.
  - El resto: 10 aseguradoras, 14 patrimonios autónomos, 4 de otros servicios financieros, 1 titularizadora (BIT) y 1 municipio (MLP).
  - En el sistema, AGU dejó de publicar en 2022-03 y MSC en 2025-09. CJN es una cooperativa.
  - **La evaluación económica debe recalcularse con 50 (sector real) o, como máximo, 80, no con 100.**
- **Datos 2026 y reproceso** (cambian solo datos, no código, así que no hay commit):
  - Se aplicó la migración `financials.0003` en la BD real.
  - Se descargaron 2026-T2 (52 procesados) y 2026-T3 (50 procesados).
  - Faltan AGU y MSC, que ya no publican, y NXS y PIN, que todavía no subieron el T3.
  - Se reprocesaron los PDF guardados con el parser nuevo: **2014 reportes PROCESADO**, 51.565 cuentas, unidad `MILES_BS` en todos.
  - Quedan 233 en ERROR:
    - 231 por 404.
    - NUT 2021-T1, rechazado por fecha: el PDF es de 2023-03-31.
    - GYE 2024-T2: el PDF no trae montos.
  - Datos para el backtesting: **2026-T1 a T3 disponibles**.
- **Validación contable** (commit `98b748a`, comando `validar_contabilidad`):
  - Informe en `docs/validacion/informe_validacion_2026-12-06.md` y hallazgos en `docs/validacion/hallazgos_contables_2026-12-06.csv`.
  - **0 descuadres** de la ecuación contable (tolerancia de 1 mil Bs). No es un sesgo: ningún reporte fue rechazado por descuadre en la limpieza.
  - 200 hallazgos para revisar:
    - 79 variaciones mayores a ±50 %.
    - 64 con totales faltantes. 41 son de BIT, sin pasivo no corriente, y 23 no traen subtotales de activo.
    - 43 con activos negativos.
    - 14 huecos en las series.
  - Hallazgos que **no son errores**:
    - MSC trae como activo negativo la depreciación y la amortización acumuladas: son cuentas regularizadoras.
    - Las variaciones de VAH son reales, porque la ecuación cuadra en todos sus trimestres; son pasivos muy chicos frente al activo.
  - Implicación para la IA: la variación porcentual del pasivo es muy ruidosa cuando la base es chica. Conviene evaluar con sMAPE o MAE además de MAPE, y revisar BIT antes de entrenar.

### 1.10 Revisión de signos y red neuronal (6/12/2026)

- **Signos dudosos (commit `01af545`):**
  - El sistema ya no invierte signos.
  - Nuevo estado `REVISION` cuando el pasivo total es negativo o la ecuación no cuadra.
  - Si invertir pasivo y/o patrimonio cuadra la ecuación, se guarda como **sugerencia** sin aplicarla.
  - Un patrimonio negativo solo deja una observación.
  - Los reportes en revisión no generan indicadores y quedan fuera del entrenamiento.
  - En toda la base hay uno solo: MSC 2025-T3, con pasivo −2.530.487 y patrimonio −6.253.425 en el PDF; la sugerencia es invertir ambos.
- **`feat/pipeline-v2` subida a origin** después del commit `01af545`. Los commits posteriores (`f70318c`, `4058b7a`, `ae63585`) **todavía no se subieron**.
- **Criterio de aceptación** en `docs/ml/criterio_aceptacion.md` (commit `f70318c`, hecho ANTES de entrenar).
  - Se usa el MAE de la variación logarítmica en h=1, promediando las 3 variables, contra la mejor referencia.
  - Tiene que ganar en el origen principal 2025-T4 **y** en al menos 2 de los 3 orígenes de robustez.
- **Red neuronal (commit `4058b7a`):**
  - Código en `backend/ml/proyeccion/`.
  - Comando `manage.py entrenar_proyeccion [--desde-snapshot]`, que tarda unos 5 minutos en CPU y es determinista.
  - Modelo en `backend/ml_models/proyeccion/v1/`, con dependencias en `requirements/ml.txt` (torch CPU y matplotlib).
  - Informe en `docs/ml/informe_red_neuronal.md`, con gráficos de DIN, IEL, TCB y TDE.
  - **Modelo elegido por validación interna:** `mlp_v6_o64`, un MLP con ventana de 6 trimestres y 64 neuronas que promedia 3 semillas. Pronostica de forma directa h=1..4. El GRU quedó apenas detrás en validación: 0,0488 contra 0,0484.
  - Se usaron ventanas de 4 y 6 trimestres, no de 8: con 8 se perdían 8 de las 44 empresas evaluables.
  - **MAE de la variación en h=1** (la mejor referencia siempre fue la naive):

    | Origen | Red | Naive | ¿Mejora? |
    |---|---:|---:|---|
    | 2025-T4 (principal) | 0,0506 | 0,0528 | Sí |
    | 2022-T4 | 0,0551 | 0,0551 | No, por 0,00005 |
    | 2023-T4 | 0,0436 | 0,0422 | No |
    | 2024-T4 | 0,0507 | 0,0526 | Sí |

  - **Veredicto: NO cumple el criterio.** Gana en el origen principal y en 1 de 3 de robustez. No se cambió el criterio.
  - **Limitaciones:**
    - Entre 35 y 42 empresas por origen, así que las diferencias de milésimas pueden no ser significativas.
    - La banda 10–90 % cubrió el 74 % de los valores reales, contra el 80 % esperado, y solo el 49 % en patrimonio a h=3: es angosta.
    - El pasivo es ruidoso en empresas donde el pasivo es chico frente al activo.
    - No usa variables externas.
    - El modelo guardado usa datos hasta 2025-T4; para producción habría que reentrenarlo hasta 2026-T3.
- **`.gitattributes`** (commit `ae63585`): los CSV y JSON de ML se guardan sin conversión de fin de línea, para que el hash del snapshot (`2c5b4049…`) se reproduzca en cualquier clon.
- **Experimento 2 (red v2), todo subido a origin:**
  - **Criterio 2** en `docs/ml/criterio_aceptacion_v2.md` (commit `c3c4515`). Se declara fijado DESPUÉS de conocer el experimento 1, pero antes de entrenar la v2.
  - **Commits:** `870b682` features, `d5be46d` criterio 2 y bootstrap, `2e66d9a` bandas conformal y corrida completa, `54d28e9` informe.
  - **Comando:** `manage.py entrenar_proyeccion --experimento v2 [--desde-snapshot]`, unos 12 minutos en CPU. El experimento 1 se sigue reproduciendo byte a byte.
  - **Salidas:** modelo en `backend/ml_models/proyeccion/v2/`, informe en `docs/ml/informe_red_neuronal_v2.md`, gráficos en `docs/ml/img/v2/`.
  - **Features usadas:**
    - utilidad trimestral sobre patrimonio, desacumulada con el cierre fiscal inferido, y su cambio;
    - disponibilidades sobre activo;
    - posición en el año fiscal;
    - marca de "inferencia dudosa".
  - **Feature descartada: deudas bancarias.** El contenido de la cuenta cambia en 2024-T1: en el esquema de 5 dígitos, TDE, NIB, EPE y FBF incluían ahí sus emisiones de valores.
  - **Cierres inferidos** (con datos ≤ 2025-T4): 34 de 52 confiables (23 en diciembre, 8 en marzo, 3 en junio) y 18 dudosos.
  - **Modelo elegido:** `mlp_v6_o32`, ensamble de 3 semillas.
  - **Veredictos de la v2:**
    - Criterio 2: **CUMPLE**. Gana en el origen principal, en 3 de 3 orígenes de robustez, y el bootstrap da una diferencia contra la naive de −0,00236, con IC 95 % [−0,00375, −0,00105].
    - Criterio 1: **NO CUMPLE**. En h=1 gana solo 1 de 3 orígenes de robustez.
  - **Hallazgo clave:** la v1 también cumple el criterio 2, con la misma diferencia (−0,00236, IC [−0,00387, −0,00099]). La diferencia v2 − v1 es ≈ 0, con IC [−0,00061, +0,00069]: **las features nuevas no aportan nada medible**. La ventaja sobre la naive es de alrededor del 4 % del MAE y aparece sobre todo en h=2..4.
  - **Bandas conformal** (objetivo 80 %): cobertura global de 75,8 % en v2 y 75,7 % en v1, contra 74,2 % de las bandas originales. En 2025-T4 cubren solo el 63 %, porque 2026 se movió más que los años de calibración.
- **DECISIÓN (Ignacio, 6/12/2026): el modelo final es la v1** (`mlp_v6_o64`, solo con los rezagos de las 3 variables, el trimestre y el sector).
  - Motivo: rinde igual que la v2 (v2 − v1 ≈ 0) y es más simple de explicar y de desplegar.
  - La v2 queda en el repo como experimento documentado.
  - **Bandas:** conformal rolling, por horizonte y variable, con objetivo del 80 %. Se presentan como **orientativas, con un aviso visible**: la cobertura real fue del 75,8 % global y del 63 % en 2026.
  - **Horizonte máximo validado: 4 trimestres, no 12.** Esto reemplaza lo que decía la sección 1.1. No se ofrecen proyecciones más allá de h=4.
  - **Conclusión para la defensa:**
    - La red mejora de forma significativa a la naive, en alrededor de un 4 % del MAE, en h=2..4. El bootstrap pareado por empresa da un IC 95 % por debajo de 0.
    - **No hay ventaja en h=1**: no cumple el criterio 1.
    - **Las features de utilidad (cierre fiscal inferido) no aportaron**: v2 − v1 ≈ 0.
    - El criterio 2 se declara fijado después del experimento 1.
  - Pendiente: reentrenar la v1 con datos hasta 2026-T3 antes de usarla en producción.
  - **No se integró nada en el frontend.**

## 2. Orden de trabajo

### Plan acordado (6/12/2026) — reemplaza el orden original a partir del paso 3

Hecho: diagnóstico, datos (pipeline v2, reproceso, validación contable) e IA (experimentos 1 y 2, modelo final v1). Todo está en `feat/pipeline-v2`.

- **Domingo 6/12:**
  - Integrar la proyección:
    1. Reentrenar la v1 con datos hasta 2026-T3.
    2. Crear el endpoint.
    3. Pantalla "Proyección financiera" funcional: validación 2026 (predicho vs. real), proyección a 4 trimestres, bandas conformal y aviso de que son orientativas.
    4. Versiones del modelo y botón de reentrenamiento con champion/challenger (sección 1.1).
  - Corregir lo crítico de seguridad:
    - `SECRET_KEY` nueva, leída desde una variable de entorno.
    - Permisos por rol e IDOR.
    - `/usuarios` sin CI ni celular.
    - CORS restringido.
    - Límite de peticiones.
  - Auditoría real (sección 1.4): altas, bajas y modificaciones con valor anterior y nuevo.
- **Estado al cierre del domingo 6/12** (todo en `feat/pipeline-v2`, pusheado):
  - HECHO — Proyección integrada (backend, pantalla, versiones, champion/challenger).
  - HECHO — Seguridad crítica (b2863c8, 186cf7e). Pendientes:
    - `DRF_NUM_PROXIES` en el despliegue (probablemente 1).
    - La `SECRET_KEY` vieja quedó en el historial de git: considerarla comprometida.
    - Health check sin `connect_timeout` en la BD.
    - Throttling en LocMem, por proceso.
    - Usuarios solo-Google sin forma de fijar contraseña: decidir con el login con usuario y contraseña.
  - HECHO — Auditoría real (57478d9, cce69e9): bitácora inmutable, `/api/auditoria/`, pantalla "Bitácora del sistema".
  - HECHO — Matriz de permisos por rol (1caba18):
    - Lectura, proyección y exportación: todos los roles.
    - Crear, editar y cambiar estado de empresas, sectores y reportes; recalcular; actualizar reportes: Administrador y Analista.
    - Borrar empresas, sectores y reportes: solo el Administrador.
    - Bitácora: Administrador y Auditor.
    - Usuarios, backups y reentrenamiento: solo el Administrador.
  - REGLA para la futura Planificación: el Administrador crea y asigna planes; el Analista ve los suyos y actualiza su estado; el Auditor y el Inversionista no la ven.
  - HECHO — Simulador SVM retirado (339724d, 1b86d83, dafa29c). Se borraron el SVM, los `.pkl`, `CanSimulate` y `build_financial_dataset`; se actualizaron qa-tester y README. El código viejo está en el tag `v1-pre-defensa`.
    - `score_financiero` y `/recomendaciones/top/` NO usaban el SVM: usan una fórmula fija (35 % liquidez, 35 % endeudamiento, 20 % crecimiento, 10 % solvencia), base para la futura clasificación por reglas (bien / en observación / en riesgo).
  - HECHO — Retiro de la biometría: endpoints, app, AWS, boto3 y BiometricWizard (ver git log).
    - El usuario debe quitar de `backend/.env.example`: `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_DEFAULT_REGION`, `AWS_S3_BUCKET_NAME`. Claude no puede editar `.env*` por permisos.
  - PENDIENTE — Quitar `scikit-learn`, `scipy`, `joblib` y `threadpoolctl` de `backend/requirements/base.txt`. Verificado: nada los importa y `pip show` dice que solo los requiere sklearn.
  - PENDIENTE — Asistente GEDECON (reemplaza ChatBBV con Gemini):
    - LLM local con Ollama: 0.40.21 instalado; la PC tiene 16 GB de RAM y GPU Intel Iris Xe, así que corre en CPU.
    - RAG determinístico, sin tool-calling:
      - el backend detecta empresas o sector en la pregunta y arma el contexto con datos reales (último trimestre, indicadores, clasificación, variación y proyección v1 con banda y aviso);
      - el prompt exige solo cifras del contexto, citar el trimestre, decir "no tengo ese dato", no dar asesoría y responder en español.
    - Respaldo con plantilla fija si Ollama falla o pasa el timeout.
    - Variables de entorno: `OLLAMA_BASE_URL`, `OLLAMA_MODEL`, `OLLAMA_TIMEOUT`. El usuario debe agregarlas a `.env.example`.
    - Historial por usuario, borrado al cerrar sesión; códigos de error reales; mantener el límite de peticiones; registrar en la bitácora sin texto con datos personales.
    - Quitar `google-genai` y `GEMINI_*`.
    - Tests:
      - ninguna cifra fuera del contexto, verificado automáticamente sobre las 10 preguntas;
      - respaldo funcionando con Ollama apagado.
    - Comparativa de modelos:
      - el usuario autorizó descargar `qwen3.5:4b`, `gemma4:e2b` y `llama3.2:3b`; las descargas se lanzaron el 6/12;
      - ya instalado: `qwen2.5:3b`;
      - medir con 10 preguntas reales calidad, alucinaciones (p. ej. "precio de la acción" debe responder que no tiene el dato) y tiempo; recomendar un modelo con la RAM necesaria.
  - Hallazgos sobre el ChatBBV actual: envía solo el texto, sin historial ni datos; guarda `localStorage` sin separar por usuario y no lo borra al cerrar sesión; si Gemini falla responde 200 con una disculpa.
  - Forma de trabajo pedida por el usuario: un solo revisor y solo en cambios críticos (seguridad, datos, modelo); sin revisores en UI o texto; menos agentes en paralelo.
- **Estado al 8/12** (todo en `feat/pipeline-v2`, pusheado):
  - Rediseño del frontend: login, landing `/inicio`, marca GEDECON S.R.L. (b3bf2e3).
  - Bloque 1 (b7238e4):
    - Login con correo conectado; rol por prioridad.
    - `crear_usuarios_demo --password <clave>` o variables `DEMO_PASSWORD_<ROL>`.
    - `/api/docs`, `/api/schema` y `/api/redoc` solo para el Administrador.
    - Emails enmascarados en el dashboard.
    - `Usuario.activo=False` bloquea el login.
    - Logger `seguridad`.
    - Asistente GEDECON con plantilla de datos reales; Ollama opcional con `OLLAMA_*`; Gemini eliminado.
    - Se quitaron opencv, camelot y tabula.
  - Bloque 2 (0387a0d):
    - Validaciones en backend y frontend.
    - Filtros por sector y trimestre.
    - Exportación para el Inversionista.
    - `docs/respaldos.md` y `docs/normalizacion_3fn.md`.
  - Parte A (a394537): contraseñas de los tests generadas en tiempo de ejecución.
    - Alerta de GitGuardian sobre `b7238e4`: claves de prueba; se marca como falso positivo.
    - La SECRET_KEY vieja sigue en el historial (29cbb3b): no reutilizarla.
  - Parte B (57d0205):
    - Bitácora con rol y módulo, consultas, exportaciones, respaldos y accesos denegados.
    - Exportación PDF, Excel y CSV de la bitácora y los reportes.
    - Respaldos completos o por módulo, con historial, descarga y restauración desde la UI con doble confirmación.
    - La bitácora no se restaura, por inmutabilidad.
    - Migración `audit.0003`.
  - Suite: 797 tests.
  - Saltado:
    - Endpoint de comparación de empresas: no existe.
    - Programador automático de backups: decisión del usuario.
    - No hay indicadores de rentabilidad en el catálogo.
  - El usuario debe editar `.env.example`:
    - Quitar `GEMINI_API_KEY` y `AWS_*`.
    - Agregar `OLLAMA_*` y `DEMO_PASSWORD_*`.
  - Despliegue: plan propuesto, pendiente de confirmación del usuario. Antes de desplegar:
    - agregar `whitenoise` al MIDDLEWARE, para los estáticos del admin;
    - en la nube, `BACKUPS_DIR` es disco efímero.
- **Estado al 9/12** (correcciones de pruebas locales, `CORRECCIONES_PRUEBAS_LOCAL.md`; todo en `feat/pipeline-v2`, pusheado, sin desplegar):
  - Bloque 1 (f2f0ed6): landing en la raíz, perfil, menú en español y contraste AA.
  - 15 Revisión humana (3ebc8ca backend, 08ed433 web): cola de revisión, visor de PDF, aprobar o corregir con auditoría; rutas `/reportes/revision` y `/reportes/:id/revision`.
  - 18 Proyección desde la ficha (08ed433): botón "Realizar proyección" en `/company/:id`. Se quitó "Proyección financiera" del menú; `/proyeccion` redirige según el rol.
    - Decisión: la página de proyección queda solo para el Administrador como "Modelo de proyección" (`/admin/proyeccion`), para no perder la validación, las versiones y el reentrenamiento.
  - 11 y 12 Notificaciones y bienvenida (495419c backend, 7b5c044 web): campana con eventos reales por rol (`/api/notificaciones/`, sondeo cada 60 s, sonido silenciable) y bienvenida como toast.
  - 14 Pipeline (1c23809 backend, 70a5689 web): KPIs, gráficas por gestión, errores por etapa e historial con usuario (`/api/pipeline/resumen/`). `ProcesoCarga` guarda el usuario.
  - 13 Gráficas por rol (d08bd31 backend, 4acae88 web): `/api/dashboard/paneles/` con secciones de auditoría, análisis y mercado según el rol.
  - 17 Modal del evento de auditoría (151cb56): cabecera con ícono y severidad; bloques quién, cuándo, dónde (navegador legible) y qué; diff resaltado; valores sin JSON crudo; copiar ID y exportar a JSON.
  - 16 Respaldos (8aac1c3 backend, 8ccff80 web):
    - KPIs: total, último respaldo y espacio usado.
    - Filtros por fecha, tipo, usuario y módulo.
    - Detalle por módulo con registros por tabla (`GET /api/backups/<nombre>/`).
    - El autor de los respaldos viejos se recupera de la bitácora.
  - 20 Ficha de empresa (4ff7276):
    - Se quitaron los gráficos 3D.
    - Histórico solo en línea.
    - Composición en barras apiladas pasivo + patrimonio. Corrige un bug: antes se apilaba también el activo y se contaba dos veces.
    - Semáforo de ratios (liquidez, endeudamiento, capital de trabajo) con bandas de umbral.
    - Comparación sectorial en barras 2D.
  - 19 Saltado (opcional): no hay vista de comparación de varias empresas donde superponer las proyecciones. Hay que decidir dónde va antes de hacerlo.
  - Migraciones aplicadas en la BD local: `financials.0005`, `audit.0004`, `processing.0002`. Aplicarlas en cualquier otra BD antes de usar estas funciones.
  - Suite: 859 tests en verde. `tsc` y `npm run build` sin errores; los 3 avisos de CSS "Unexpected )" son del template y vienen de antes.
  - No verificado en el navegador: las gráficas nuevas (paneles, pipeline, ficha) solo se comprobaron con `tsc` y build.
  - Despliegue: `media/` (fotos de perfil), los PDF descargados y `BACKUPS_DIR` viven en disco efímero en Render o Railway; se pierden en cada redeploy si no se monta un volumen o un almacenamiento externo.
  - `components/visuals/FinancialBuilding3D.tsx` quedó sin uso (ya lo estaba antes); se puede borrar.
- **Lunes 7/12:**
  - Despliegue en Render o Railway (sección 1.7).
  - Asistente del pipeline con revisión (sección 1.3).
- **Martes 8/12:**
  - Planificación con calendario.
  - Reporte de clasificación.
  - Notificaciones reales.
  - Login con usuario y contraseña.
  - Rediseño visual: sistema de diseño GEDECON y landing.
- **Miércoles 9/12:**
  - VPP y DuPont, si responde el Lic. Avalos. El Estado de Resultados ya está verificado (sección 1.9).
  - Evidencia para anexos (backlog e).
  - Documento y presentación (sección 4).

### Orden original (referencia)

1. **Diagnóstico:** generar ESTADO_PROYECTO.md (sección 3).
2. **Datos:** análisis exploratorio + validación contable de lo ya cargado (detecta errores existentes).
3. **IA:** red neuronal + backtesting + comparación con modelos simples → módulo de Proyección → reentrenamiento por versiones.
4. **Indicadores:** DuPont, VPP y los demás, según los rubros disponibles.
5. **Pipeline:** asistente con revisión y validación automática.
6. **Administración:** auditoría, plan de análisis con calendario, reporte de clasificación.
7. **Notificaciones.**
8. **Seguridad.**
9. **Despliegue** (en paralelo desde el lunes).
10. **Documento y presentación.**

## 3. Primer paso: diagnóstico (no modificar nada todavía)

Generar ESTADO_PROYECTO.md con:
1. Estructura del proyecto y stack con versiones.
2. Pipeline de datos real (archivos y funciones), modelos y tablas de la base de datos, y si está en 3FN.
3. Dataset:
   - Número de empresas y sectores.
   - Trimestres por empresa (mínimo, promedio y máximo) y rango de fechas.
   - Si existen 2026-T1 a T3.
   - Columnas exactas y rubros extraídos.
4. ML actual: archivos, objetivo, variables, división, métricas y dónde se consume en backend y frontend.
5. Funcionalidades: CRUD/ABM, logs/auditoría, backups, validación de campos, dashboard, reportes dinámicos, roles. Para cada una: completo / parcial / falta.
6. Seguridad actual frente a la sección 1.6.
7. Errores, TODOs y partes incompletas.

## 4. Documento y presentación (al final)

- **Documento base:** PROYECTO_INTEGRADOR_III_IGNACIO_ZARATE_H4.docx (Ignacio lo tiene). Respetar su formato:
  - Estilos Unifranz/CONTENIDO, Arial 12, negro, doble espacio.
  - Leyendas con campo SEQ; actualizar en Word con Ctrl+E y F9.
- **Cambios por la red neuronal:**
  - Título (hoy dice "máquinas de vectores de soporte").
  - Objetivo general: además corregir "para la de extracción".
  - OE5, CRISP-DM del cap. 5, resultados, cap. 7 IA, conclusiones.
- **Agregar:** análisis exploratorio de datos, módulos nuevos (proyección, indicadores DuPont/VPP, pipeline con validación, auditoría, planificación, notificaciones), seguridad y despliegue.
- **Cifras del proyecto (no cambian salvo nuevo cálculo):**
  - PV Bs 33.645,43 (PVF Bs 40.054,09).
  - VAN Bs 9.538,30; TIR 27,89 %; B/C 1,28.
  - COCOMO II calibrado A = 0,380 (diferencia −0,06 % vs. PEP).
  - Las métricas del SVM (exactitud 77,72 %, F1 75,02 %) quedan obsoletas cuando entre la red neuronal.
- **Presentación (artefacto de diapositivas):** https://claude.ai/artifact/2kfreiZgR2f9vRXUSbrRqH
  - Actualizar: título, OG, OE5, metodologías, resultados, conclusión y la diapositiva "Presentación del software".
  - En la diapositiva del software dejar solo funcionalidades reales; confirmar los backups.

## 5. Backlog de pulido (no hacer hasta la etapa de pulido)

- **(a)** En el dashboard, separar los estados "No publicado" (404), "Rechazado por validación" y "Error de procesamiento". Hoy aparecen 233 reportes "con error" mezclados, y además se suma el estado "En revisión".
- **(b)** "Empresas activas" muestra 54, pero AGU (último trimestral 2022-03) y MSC (último 2025-09) ya no publican. Hay que distinguir "registrada" de "publica actualmente".
- **(c)** Traducir los textos de la plantilla TailAdmin que quedaron en inglés.
- **(d)** Reemplazar las notificaciones falsas de la campana (demo de TailAdmin con nombres ficticios) por las notificaciones reales de la sección 1.5.
- **(e) Evidencia para anexos**, después de elegir el modelo final, en `docs/ml/anexos/`:
  - Notebook Jupyter reproducible organizado según CRISP-DM.
  - Dataset en CSV y en Excel, con diccionario de variables y hash.
  - Curvas de aprendizaje.
  - Predicho vs. real.
  - Residuos.
  - Error por horizonte.
  - Cobertura de las bandas.
  - Gráficos por empresa.
