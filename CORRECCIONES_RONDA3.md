# CORRECCIONES — Ronda 3 (FINAL, pruebas del 9/12)

Estado previo: la adenda de gráficas está terminada (commits ea0173d … 9c4ebca). Este
archivo es la **última tanda**: cuando termine, el sistema queda cerrado en funcionalidad.

Orden de ejecución: **0 → P0 → P1 → P3 → P2**. Reglas:
- un commit + push por ítem en `feat/pipeline-v2`, con tests + tsc + build;
- mantener la paleta, WCAG AA en los temas claro y oscuro, y la interfaz en español;
- no cambiar los conteos de la base: 2.247 / 2.013 / 233 / 1 son las cifras del informe.

**Regla de verificación visual.** Abrir la app en el navegador y revisar cada pantalla
tocada, en los temas claro y oscuro, antes de dar el ítem por terminado. Las dos tandas
anteriores se reportaron "sin probar en el navegador" y quedaron errores visibles. Si de
verdad no puedes abrir un navegador, dilo explícitamente en el reporte de cada ítem.

**Si la sesión llega a su límite:** antes de cortarse, actualiza HANDOFF_PROYECTO_BBV.md
con lo hecho, lo pendiente y el ítem en curso, y pushea. La sesión siguiente retoma desde
ahí.

---

## 0 — Preparación para el despliegue (PRIMERO, unos 20 min)

El repositorio se va a conectar a Railway mientras se ejecuta el resto de este archivo.
Cada push a `feat/pipeline-v2` desplegará automáticamente, así que **la rama debe quedar
desplegable desde ahora**. Solo código; no crear nada en Railway.

1. **Test inestable**: corregir `test_auditoria.py::test_direccion_no_guarda_el_domicilio`.
   Hoy busca "742" en todo el texto y a veces lo encuentra dentro de un id autoincremental.
   Hay que buscar el domicilio completo o comparar el campo exacto.
2. **Incluir en el repo `requirements/base.txt` con `dj-rest-auth==7.2.0`**, que es la
   corrección de Ignacio y hoy está sin commitear. La 7.2.2 no existe y rompe el build.
3. **`requirements/prod.txt`** con gunicorn, whitenoise y psycopg (binary). Verificar
   que instala limpio en un venv nuevo.
4. **Settings de producción**, leyendo variables de entorno y con valores seguros por
   defecto:
   - `DEBUG`, `DJANGO_SECRET_KEY`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`,
     `CORS_ALLOWED_ORIGINS`, `FRONTEND_URL`;
   - la base de datos por `DATABASE_URL` (con dj-database-url) o por `DB_*`, aceptando
     ambas formas;
   - `SECURE_PROXY_SSL_HEADER`, `STATIC_ROOT` y whitenoise en el middleware.
   - `python manage.py check --deploy` debe pasar sin errores críticos.
5. **Archivos subidos (PDF de reportes).** Reportar dónde se guardan (`MEDIA_ROOT`) y
   cuánto pesan. El disco de Railway es efímero, así que `MEDIA_ROOT` debe poder apuntar a
   un volumen montado mediante una variable (`MEDIA_ROOT=/data/media`).
   - En producción, servir los PDF por una vista autenticada o con whitenoise; que
     funcionen "Ver PDF" y la Revisión.
6. **Pipeline en producción.** Confirmar que la ejecución corre en segundo plano (hilo o
   tarea) y no dentro del request.
   - Si corre dentro del request, moverla a un hilo con su estado en la base.
   - Arranque:
     `python manage.py migrate && python manage.py collectstatic --noinput && gunicorn core.wsgi --bind 0.0.0.0:$PORT --timeout 120 --workers 2`.
7. **Frontend.**
   - Todas las llamadas usan `VITE_API_URL`; no puede quedar ningún `localhost` fijo
     (verificar con grep).
   - Agregar un script `start` para servir `dist/` con fallback de SPA (`serve -s dist -l
     $PORT` o equivalente), para desplegarlo como servicio estático.
8. **README**: sección "Ejecutar en local" (backend, frontend, restaurar el dump) y
   sección "Variables de entorno" con la lista completa, sin valores secretos.

Reportar al final del ítem 0: el comando de arranque, las variables necesarias, la ruta y
el tamaño de media.

---

## P0 — Bugs (primero)

**1. Pipeline: cancelar no funciona y el proceso tarda de más.**
- El botón "Cancelar proceso" debe detenerlo **de inmediato**. Implementar una cancelación
  cooperativa:
  - un flag en la base o en la caché por ejecución, revisado antes de cada periodo y entre
    las etapas descarga → limpieza → extracción → validación;
  - descargas HTTP con timeout corto (≤ 20 s) y sin reintentos en bucle;
  - al cancelar, la ejecución queda en estado CANCELADO, la UI se libera al instante y no
    se congela esperando la respuesta (actualización optimista + polling).
- Causa probable de la lentitud: intenta procesar **2026-T4**, que aún no existe (el
  trimestre cierra el 31/12 y la BBV publica después).
  - No encolar periodos cuya fecha de cierre más el plazo de publicación no haya pasado.
  - Mostrarlos en la lista como "No publicado aún", deshabilitados.
- Test: iniciar un rango, cancelar y verificar que el estado es CANCELADO en menos de 2 s
  y que no se procesa ningún periodo más.

**2. Gestión de usuarios: la columna "Creado" muestra "Invalid Date"** en todas las filas.
Corregir el parseo (date_joined) y usar el formato dd/mm/aaaa es-BO.

**3. Auditoría de procesos: el ícono de papelera borra registros.** Un módulo de auditoría
no puede permitir borrado, porque rompe la trazabilidad y el tribunal lo puede cuestionar.
- Quitar el botón.
- Si existe un endpoint DELETE para registros de auditoría, restringirlo o eliminarlo.
- Cualquier acción destructiva sobre reportes debe registrarse en la bitácora.

**4. Indicadores (analista e inversionista), "Comparativa sectorial":**
- las etiquetas muestran floats crudos ("2.647526627218935") y se superponen;
- las empresas sin datos aparecen como "0 0".

Corrección:
- formato es-BO con 2 decimales, y etiqueta solo al final de cada barra o en el tooltip;
- excluir del gráfico a las empresas sin datos, con la nota "N empresas sin datos";
- separar liquidez (veces) y endeudamiento (%) en dos paneles, porque no comparten eje.

**5. Mensaje de bienvenida:** hoy aparece arriba a la derecha y tapa la campana, el tema y
el menú de usuario. Reemplazarlo por un **mensaje centrado en la pantalla, tamaño mediano**:
- Texto: "Bienvenido de vuelta, {nombre}", con el rol debajo como subtítulo (p. ej.,
  "Administrador") y el ícono/logo del proyecto.
- Fondo semitransparente detrás, con animación de entrada (fade + scale), y desaparece solo
  a los **2,5 s**. Se puede cerrar antes con un clic o con Esc.
- Solo una vez por inicio de sesión (no al recargar la página). Respeta
  `prefers-reduced-motion`.
- En los temas claro y oscuro.

**5b. Quitar el eyebrow redundante del rol encima del título** en TODAS las páginas y
roles. Hoy aparece "ADMINISTRADOR" sobre "Panel del administrador", "ANALISTA" sobre
"Pipeline de datos", etc. El rol ya se ve en el badge del header.
- Dejar solo el título: "Panel del administrador", "Panel del analista", "Panel del
  auditor", "Panel del inversionista", y el nombre propio de cada página.
- Revisar el componente de encabezado de página compartido y quitar la prop o la línea del
  eyebrow en todos sus usos; no ocultarla con CSS.
- También aplica a "ADMINISTRADOR · REVISIÓN" y a "INTELIGENCIA ARTIFICIAL" en Validación
  del modelo.

**6. Inversionista, "Empresas con datos: 3":** verificar la consulta. Hay unos 50 emisores
con reportes procesados.
- Si el KPI cuenta otra cosa (p. ej., con reporte en los últimos N días), renombrarlo con
  precisión o corregirlo.
- "Reportes disponibles 2013" debe mostrarse "2.013".

**7. Recomendaciones (inversionista):** "Compra fuerte" implica una recomendación de
compra. El sistema no opera transacciones ni es un agente regulado por ASFI.
- Renombrar las categorías a: **Perfil sólido / Favorable / Neutral / Precaución / Riesgo
  alto**.
- Agregar un aviso fijo: "Análisis informativo basado en estados financieros publicados.
  No constituye recomendación de inversión."
- Muchas empresas salen 100/100, lo que indica que el puntaje se satura.
  - Revisar la escala para que discrimine: percentil dentro del sector o topes por
    componente.
  - Las entidades financieras (titularizadoras, bancos, cooperativas) tienen otra estructura
    de balance: compararlas solo contra su propio sector.
- La carga muestra skeletons varios segundos: paginar o cachear.

**7b. Contador "N hallazgos en la serie" (ficha de empresa).** Hoy enlaza a la cola de
revisión, que puede abrir vacía si ya se revisaron. Debe abrir la lista de hallazgos de esa
empresa, con todos sus hallazgos y no solo los pendientes:
- en el panel de calidad del punto 21, filtrado por empresa;
- o, mientras ese panel no exista, un modal con la tabla de `/api/empresas/<id>/hallazgos/`.

Nunca debe abrir una pantalla vacía cuando el contador es mayor que 0.


**7c. Pipeline: permitir reintentar los periodos fallidos (URGENTE para la demo).**
- Hoy los periodos con "Falló antes" no se pueden seleccionar ("Se procesarán 0
  periodos"). Deben poder **seleccionarse para reintentar**, con el chip en ámbar y el
  texto "Reintentar".
- "Ya procesado" sigue omitido por defecto. "No publicado aún" sigue deshabilitado.
- **Diagnóstico de los errores existentes:** un comando o acción de admin que revise
  con una petición HEAD (timeout de 10 s) si el PDF existe en la BBV para cada reporte en
  ERROR, y los clasifique:
  - **"No publicado por la BBV"** (gris, no es una falla del pipeline). Ejemplo: SOF
    2022-T1 y 2022-T2 no existen en bbv.com.bo, verificado a mano por Ignacio.
  - **"Reintentable"**: el PDF existe y la falla fue del pipeline.
  - Reportar los conteos de las dos categorías.
- En los KPIs y gráficas, los "No publicado por la BBV" no cuentan como error del
  pipeline: mostrarlos aparte. Ignacio aceptó que las cifras cambien respecto de los
  entregables.
- Tests: un periodo fallido se puede seleccionar y reintentar; la clasificación por HEAD
  (con mock).

---

## P1 — Consistencia y limpieza

**8. KPIs unificados en todos los roles.** Crear un componente `KpiCard` único (ícono con
color, valor, subtítulo y efecto hover) y usarlo en los dashboards de Admin, Analista,
Auditor e Inversionista y en el Pipeline.
- Admin: hoy son 7 tarjetas en una grilla 3+3+1 con una huérfana. Reorganizar:
  - Fila 1 (4): Usuarios · Empresas · Sectores · Reportes totales.
  - Fila 2 (3): Procesados · En revisión · Con error. Cada una con su % sobre el total.
- "54 activas" debajo de Empresas: mostrar el conteo real de emisores con reportes, o
  quitar el subtítulo.
- Grilla responsive sin huecos: 4/3 columnas en desktop, 2 en tablet, 1 en móvil.

**9. Gestión de usuarios:** el botón "+ Crear usuario" va a la **derecha**, alineado con la
barra de búsqueda y el filtro de grupo (patrón estándar: búsqueda y filtros a la izquierda,
acción primaria a la derecha).

**10. Barras de desplazamiento.**
- Sidebar: ocultar la barra visualmente y mantener el scroll con la rueda o el touch:
  `scrollbar-width: none` + `::-webkit-scrollbar { display: none }`.
- Contenido principal: no ocultarla del todo, porque es la única referencia de posición.
  Dejarla **delgada (6 px), sobrepuesta y con los colores del tema**: transparente en
  reposo y visible al hover.
- Que las tablas no se descuadren: el contenedor de cada tabla con `overflow-x: auto`,
  `min-width` por columna y `white-space: nowrap` en estados y botones.

**11. Ficha de empresa:** quitar el botón "Volver" de la cabecera; el sidebar y el
navegador ya cumplen esa función. Mantener "Realizar proyección" arriba y el bloque de
proyección debajo del histórico (ese se revisa después).

**12. "Modelo de proyección" en el sidebar.** Esa página NO es la proyección de una empresa
(esa ya está en la ficha). Es la **validación del modelo**: MAE de la red neuronal frente a
naive, y cobertura de bandas.
- Renombrarla a **"Validación del modelo"**, solo para Administrador.
- Quitar de ella el selector de empresa con la proyección individual, porque duplica la
  ficha.
- *(Si Ignacio decide eliminarla del todo, moverla como pestaña dentro de Auditoría.)*

**13. Perfil, sección Configuración:** los switches "Tema oscuro" y "Sonidos" no reflejan el
estado real ni se ven bien.
- Sincronizar con el estado global: el switch de tema y el botón ☀/☾ del header deben
  cambiar juntos.
- El "thumb" debe desplazarse; colores de on/off distinguibles en ambos temas;
  `aria-checked`.
- Probar los dos sentidos.

**14. Exportar en el dashboard del inversionista:** quitar "Exportar CSV/Excel" del
dashboard, porque no está claro qué exporta. Mover la exportación a las vistas donde tiene
sentido: indicadores de una empresa y lista de seguimiento. Aplicar el mismo criterio en el
dashboard del analista: cada exportación debe decir qué contiene.

**15. Analista, gráfica "Cobertura de datos por sector":** los nombres de los sectores se
superponen en el eje X. Usar **barras horizontales** con nombre completo, ordenadas de
mayor a menor.

**16. Pipeline, gráfica "Ejecuciones por gestión":**
- La barra roja de 2026 viene de intentos sobre periodos aún no publicados.
- En la gráfica (no en la base), distinguir "No publicado" (gris) de "Fallida" (rojo),
  manteniendo los conteos de la base intactos.
- La leyenda "Fallidas" sale en rojo sobre fondo oscuro con contraste bajo: el texto de la
  leyenda va en color de texto y el color solo en el marcador.

---

## P2 — Enriquecer pantallas pobres

**17. Dashboard del inversionista ("especial").**
- KPIs: Empresas en seguimiento · Emisores con datos · Último periodo publicado ·
  Sectores.
- **Top 5 mayor crecimiento** y **Top 5 menor crecimiento** del patrimonio (variación
  interanual del último periodo), con sparkline y clic a la ficha.
- Gráfica: **evolución del patrimonio agregado por sector** (líneas, top 5 sectores) o
  mapa de calor sector × año de crecimiento.
- "Perfiles destacados": las 4 mejores del índice, con la misma tarjeta de Recomendaciones.
- Seguimiento vacío: en lugar del texto, mostrar 3 sugerencias con botón "Seguir".
- **Seguimiento en el backend**, no en el navegador. Hoy dice "guardado en este equipo",
  y en la demo desde otra PC aparecerá vacío.

**18. Empresas y seguimiento: tarjetas tipo terminal financiera.** Cada tarjeta debe tener:
- nombre, código (no repetido: hoy dice "CMI · CMI") y sector;
- **patrimonio** del último periodo y **variación %** (▲ verde / ▼ rojo);
- **sparkline** de 8 trimestres;
- **índice GEDECON** (0–100) en estrellas o una barra;
- chips de liquidez y endeudamiento con semáforo;
- último periodo reportado;
- botón Seguir / Siguiendo (estado persistente).

Orden por defecto: índice descendente. Filtros: sector, "solo con datos", "solo
seguidas".

**19. Recomendaciones:** con las categorías del punto 7, cada tarjeta muestra:
- índice y estrellas;
- 2–3 **fundamentos** concretos (p. ej., "Liquidez 1,8× (sector 1,3×)", "Endeudamiento
  42 % (sector 55 %)", "Patrimonio +12 % interanual");
- tendencia (sparkline);
- enlace a la ficha.

Filtro por categoría y orden.

**20. Indicadores / Panel de análisis avanzado (analista e inversionista).**
- Hoy, sin empresa elegida, solo hay un selector en una página vacía. Reemplazar por un
  **buscador con autocompletado**, con la lista de empresas recientes o seguidas como
  accesos rápidos y una vista inicial útil (ranking sectorial del indicador elegido).
- Unificar el título: "Indicadores financieros" en ambos roles.
- Hay "Toolkit Financiero" y "entidad": usar "empresa".

**21. Auditoría de procesos.** Hoy repite la tabla de Reportes. Convertirla en el módulo de
**control de calidad** que respalda el Anexo Six Sigma del informe.
- KPIs: reportes evaluados, defectos, **DPMO**, **nivel sigma**, tasa de error, tiempo
  medio de procesamiento. Calculados en el backend con las mismas fórmulas del anexo; deben
  dar DPMO 3.842 y sigma 4,17 con los datos actuales.
- **Gráfica p por trimestre** (p̄, LCS, LCI) y **Pareto de hallazgos** (VARIACION_ATIPICA,
  TOTAL_FALTANTE, ACTIVO_NEGATIVO, HUECO_SERIE).
- Tabla con filtros por fecha, etapa en que falló, tipo de hallazgo y empresa.
- Detalle de cada reporte: línea de tiempo de etapas con duración, error y hallazgos.
- **Exportar PDF/Excel** del informe de calidad, con fecha, filtros aplicados y usuario que
  lo generó.

**22. Revisión de reportes.** La pantalla (PDF + datos extraídos) está bien. Ajustar el
flujo:
- La sección "Revisión" del sidebar es la **cola de reportes en estado REVISIÓN**, con un
  badge numérico.
- Al terminar una ejecución del pipeline con reportes en revisión, mostrar un toast y un
  botón "Revisar ahora (n)" que abre el primero de la cola.
- En Reportes y Auditoría, para los reportes PROCESADOS el botón se llama
  **"Ver extracción"**, en modo solo lectura; "Revisar", con acciones, solo para los que
  están en REVISIÓN.
- Mantener la tarjeta de la ecuación contable, con el texto: "Validación: Activo − (Pasivo
  + Patrimonio) = 0,00 · tolerancia ±1 por redondeo". Si no cuadra, la tarjeta se pone
  roja con la diferencia.

---

## P3 — Onboarding del pipeline (asistente de carga con verificación)

**Referencias de Ignacio:**
1. Un sistema previo de OCR clínico. A la izquierda va el documento original con visor
   (scroll y "Abrir en otra ventana"). A la derecha, los campos estructurados agrupados por
   sección. Cada campo muestra el valor extraído, el tipo, la etiqueta "Confiable" y las
   acciones **Confirmar / Editar / No legible / No aplica**. Arriba hay un banner
   "Verificación pendiente: resuelve N campos", con el botón "Finalizar verificación"
   deshabilitado hasta resolverlos, filtros "Todos (38) / Solo revisables (1)", buscador y
   "Agregar campo".
2. El estilo de los **onboardings de banca móvil** (prueba de vida o verificación de
   carnet): un paso por pantalla, una barra de pasos arriba, animaciones de "escaneando",
   checks animados al completar cada etapa y una pantalla final de éxito.

**Objetivo:** que cargar un periodo se sienta así de guiado y profesional, con datos
financieros en lugar de clínicos. Reemplaza al formulario actual de "Nueva ejecución" en
`/pipeline`. Los KPIs, las gráficas y el historial de la página se quedan debajo o en una
pestaña "Resumen".

### Estructura: asistente de 4 pasos

Arriba, un stepper horizontal con ícono, número y título; en móvil, vertical. Los pasos
completados llevan un check animado, y el paso actual se resalta con el primario `#1D5F9E`.
Cada paso entra con una transición (fade + slide). Usar framer-motion si ya está instalado;
si no, CSS. Respetar `prefers-reduced-motion`.

**Paso 1 — Selección**
- Buscador de empresa con autocompletado (nombre o código BBV) y tarjeta de la empresa
  elegida: sector y último periodo cargado.
- Modo "Periodo" o "Rango de años". Grilla de trimestres como chips con estados:
  - **Ya procesado** (gris, se omite);
  - **Disponible**;
  - **No publicado aún** (deshabilitado, por la regla de fecha de cierre más plazo del
    punto P0-1);
  - **En revisión** (ámbar, enlaza a la verificación).
- Resumen: "Se procesarán N periodos". Botón **Iniciar**.

**Paso 2 — Descarga y extracción (la pantalla tipo prueba de vida)**
- Por cada periodo, una tarjeta con la **miniatura del PDF** y una **línea de escaneo
  animada** recorriéndola mientras extrae.
- Debajo, las 4 etapas: **Descarga → Limpieza → Extracción → Validación**. Cada una con
  spinner, check animado o una ✕ con el motivo, y su duración.
- Progreso global: "3 de 8 periodos" con una barra.
- Estado real desde el backend por polling (≤ 1,5 s) o SSE; nada simulado.
- **Cancelar** siempre visible y efectivo al instante (P0-1).
- Si un periodo falla, se marca y el resto continúa. Al terminar se muestra un resumen:
  - verdes: cuadran y no tienen hallazgos;
  - ámbar: requieren verificación;
  - rojos: error.
- Opción, activada por defecto: **"Aprobar automáticamente los periodos que cuadran sin
  hallazgos"**. Sin esto, un rango de 10 años obligaría a revisar 40 periodos a mano. La
  aprobación automática queda registrada en la bitácora como "aprobado por regla".

**Paso 3 — Verificación (como la referencia del OCR clínico)**
- Solo los periodos ámbar, con navegación "Periodo 2 de 5" (anterior / siguiente).
- Columna izquierda: el **PDF original** con el visor actual, zoom y "Abrir en otra
  ventana".
- Columna derecha: las **cuentas extraídas agrupadas** en Activo corriente / Activo no
  corriente / Pasivo corriente / Pasivo no corriente / Patrimonio, en acordeones con un
  contador.
  - Cada cuenta muestra código, nombre, valor en formato es-BO y una **etiqueta de
    confianza derivada de reglas reales**, no inventada:
    - **Confiable**: sin hallazgos;
    - **Revisar**: VARIACION_ATIPICA o sugerencia de signo;
    - **Inconsistente**: ACTIVO_NEGATIVO, TOTAL_FALTANTE o un total que no cuadra.
  - Acciones por cuenta: **Confirmar · Editar · Aplicar signo sugerido · Descartar**.
    Editar se hace inline, con validación numérica y el valor anterior tachado.
  - "Agregar cuenta" para una que falte en la extracción.
- Arriba, a la derecha:
  - el banner "Verificación pendiente: resuelve N cuentas" (ámbar) o "Todo verificado"
    (verde);
  - la **tarjeta de ecuación contable recalculada en vivo** con cada edición:
    Activo − (Pasivo + Patrimonio) = x, tolerancia ±1; verde si cuadra, roja con la
    diferencia si no;
  - filtros "Todas (30) / Solo revisables (k)" y un buscador.
- Botón **"Aprobar periodo"**, deshabilitado mientras haya cuentas sin resolver o la
  ecuación no cuadre. Botón secundario **"Rechazar periodo"**, que pide un motivo y deja el
  estado en ERROR.
- Si el usuario sale a mitad de camino, el progreso queda guardado (estado REVISIÓN) y el
  periodo aparece en la cola de **Revisión** del sidebar (punto 22) para retomarlo.

**Paso 4 — Resultado**
- Animación de éxito: un check grande que se dibuja, al estilo de "¡Verificación
  completada!".
- Resumen:
  - periodos procesados, aprobados automáticamente, verificados a mano, rechazados y con
    error;
  - cuentas editadas;
  - ecuación cuadrada en todos los periodos.
- Acciones: **Ver ficha de la empresa · Procesar otro periodo · Ver en auditoría**.

### Trazabilidad (obligatorio)
- Cada decisión del paso 3 se registra en la bitácora: usuario, fecha y hora, reporte,
  cuenta, acción, valor anterior y valor nuevo, y motivo si es rechazo.
- El detalle de auditoría (punto 21) muestra esas decisiones en la línea de tiempo del
  reporte.

### Integración con lo existente
- Reutilizar la pantalla de revisión actual (`/reportes/:id/revision`) como base del paso
  3. Que sea **un solo componente** usado en el asistente y en la cola de Revisión; no
  duplicar.
- El punto 22 queda resuelto con este bloque: la cola, el badge y "Ver extracción" para
  los procesados.
- Tests:
  - la aprobación automática solo aprueba los periodos que cuadran y no tienen hallazgos;
  - aprobar con la ecuación descuadrada devuelve 400;
  - cada acción queda registrada en la bitácora;
  - cancelar en el paso 2 deja el estado en CANCELADO.

---

## PENDIENTE — después de esta ronda (no empezar sin que Ignacio lo pida)

**U1. Alta de usuarios segura.**
- El admin no escribe la contraseña. El backend genera una contraseña temporal aleatoria
  (12+ caracteres) y la muestra una sola vez, en un modal con botón "Copiar".
- Flag `debe_cambiar_password`: obliga a cambiar la contraseña en el primer ingreso
  (mínimo 8 caracteres, distinta de la temporal).
- Acción "Restablecer contraseña" en Gestión de usuarios, con el mismo flujo.
- Bitácora de creación y restablecimiento, sin guardar nunca la contraseña.
- Lleva tests y una migración.

**U2. Correo de invitación (depende de U1).**
- No enviar la contraseña por correo. Enviar un **enlace de activación** de un solo uso
  que vence en 48 h, para que el usuario defina su propia contraseña. El mismo mecanismo
  sirve para "Olvidé mi contraseña".
- Envío por una **API HTTPS** (Resend o Brevo, plan gratuito), no por SMTP: varias
  plataformas bloquean los puertos SMTP salientes en sus planes bajos. Configuración por
  variables de entorno: `EMAIL_PROVIDER`, `EMAIL_API_KEY`, `EMAIL_FROM`.
- Plantilla HTML con la marca GEDECON S.R.L. y versión en texto plano.
- Si el envío falla, mostrar al admin el enlace para copiarlo a mano.
- Tests con el proveedor simulado (mock).

**U3. Login con Google para usuarios creados por el admin.**
- Si entra con Google usando el mismo correo de un usuario existente, vincularlo a esa
  cuenta y conservar su rol, sin crear duplicados.
- Un usuario nuevo que entra por Google recibe por defecto el rol Inversionista.
