# HANDOFF PARA AGENTE EXTERNO — Sistema GEDECON S.R.L. (proyecto BBV)

> Documento autocontenido. Está escrito para que **cualquier agente de IA** (Copilot,
> OpenCode, Antigravity, Gemini u otro) pueda terminar el trabajo sin acceso a las
> conversaciones anteriores. Léelo **completo** antes de tocar el código.
>
> Fecha de redacción: miércoles 9/12/2026, 14:00 (hora de Bolivia, UTC-4).
> **Defensa del proyecto: sábado 12/12/2026.** El sistema ya está desplegado y funcionando.
> Todo lo que sigue es para terminar, pulir y asegurar la demostración.

---

## 0. Prompt de arranque (pégalo tal cual al agente)

```
Eres el único agente trabajando en este repositorio. Lee primero
HANDOFF_AGENTE_EXTERNO_BBV.md completo (y después HANDOFF_PROYECTO_BBV.md y
CORRECCIONES_RONDA3.md si existen en el repo). Ejecuta la "Sección 3: Paso 0 —
Diagnóstico del estado" y repórtame el resultado ANTES de modificar cualquier
archivo. Luego trabaja las tareas en el orden de la Sección 5. Reglas obligatorias:
las de la Sección 2. Responde en español.
```

---

## 1. Contexto del proyecto

### 1.1 Qué es
Sistema web de análisis financiero de las empresas emisoras de la **Bolsa Boliviana de
Valores (BBV)**. Es el proyecto de grado de Ignacio Russel Zarate Jamachi, de Ingeniería de
Sistemas en UNIFRANZ La Paz. La marca visible es **GEDECON S.R.L.** (no usar "BBV Análisis"
ni "BBV Inversiones" en la interfaz).

Funciones:
- **Pipeline:** descarga los PDF trimestrales de la BBV, extrae las cuentas del balance,
  limpia, valida la ecuación contable y detecta hallazgos.
- **Revisión humana:** PDF a la izquierda y datos extraídos a la derecha, con aprobar,
  editar o rechazar.
- **Indicadores financieros:** liquidez, endeudamiento, capital de trabajo e "Índice
  GEDECON".
- **Proyección a 4 trimestres** con una red neuronal (PyTorch).
- **Roles:** Administrador, Analista, Auditor, Inversionista.
- **Auditoría y bitácora**, **respaldos** de la base y **exportaciones** (PDF, Excel,
  CSV).

### 1.2 Stack
| Capa | Tecnología |
|---|---|
| Backend | Python **3.11**, Django 5.2.12, DRF 3.17, simplejwt, dj-rest-auth **7.2.0** (no existe la 7.2.2), django-allauth 65.18 (login con Google), PyTorch 2.15.0+cpu |
| Frontend | React + TypeScript + Vite + Tailwind (basado en la plantilla TailAdmin; no deben quedar restos visibles de la plantilla) |
| Base de datos | PostgreSQL (local 18; en producción, el PostgreSQL de Railway) |
| Tests | pytest en el backend (`backend/pytest.ini`), unos 900 tests. Frontend: `npx tsc` + `npm run build` |

### 1.3 Repositorio y rutas
- GitHub: **`IgnacioZDev7/bbv-inversiones`**.
- Ruta local (Windows):
  `C:\Users\Ignacio\Desktop\UNIFRANZ\7MO-SEMESTRE\PGM-II\Proyecto\bbv-inversiones`.
- **Rama de trabajo y de producción: `feat/pipeline-v2`.** `main` está desactualizada:
  no tocarla salvo en la tarea T-13.
- Rama `wip/p3-asistente`: el asistente de carga (P3). **Ya fue integrado** a
  `feat/pipeline-v2`; la rama queda como respaldo. No trabajar en ella.
- Backend: `backend/`, con el venv en `backend/venv` (Windows:
  `backend\venv\Scripts\python.exe`).
- Frontend: `frontend/`.
- Documentos de estado dentro del repo: `HANDOFF_PROYECTO_BBV.md` (el handoff interno,
  actualizado por las sesiones anteriores) y, si existe, `CORRECCIONES_RONDA3.md`.

### 1.4 Producción (Railway) — YA DESPLEGADO
- Proyecto Railway **"gedecon"**, con 3 servicios: `Postgres`, `backend` y `frontend`.
- URLs:
  - Sistema: `https://frontend-production-43d1b4b3.up.railway.app`
  - API / admin de Django: `https://backend-production-311a34f4.up.railway.app/admin/`
- **AUTO-DEPLOY ACTIVO:** cada `git push` a `feat/pipeline-v2` reconstruye y publica el
  backend y el frontend en producción. **Nunca pushear algo que no pase los tests y el
  build.**
- Backend:
  - Root Directory `/backend`.
  - Start command:
    `python manage.py migrate && python manage.py collectstatic --noinput && gunicorn core.wsgi --bind 0.0.0.0:$PORT --timeout 120 --workers 1`.
  - Las migraciones se aplican solas en cada deploy.
- Frontend:
  - Root Directory `/frontend`.
  - Variables: `VITE_API_URL=https://backend-production-311a34f4.up.railway.app/api` (con
    `/api`, porque `frontend/src/api/client.ts` usa `VITE_API_URL || '/api/'`) y
    `VITE_GOOGLE_CLIENT_ID`. **Las variables VITE se fijan en el build:** si cambian, hay
    que redeployar.
- **`backend/requirements.txt` es una copia PLANA de `backend/requirements/prod.txt`.**
  Railway solo copia ese archivo antes de instalar, por eso no puede llevar `-r`. **Si
  cambias `prod.txt` o `base.txt`, regenera `requirements.txt`** con este script de
  PowerShell (desde la raíz del repo):
  ```powershell
  $dir = "backend\requirements"
  function Expand($f) { Get-Content (Join-Path $dir $f) | ForEach-Object { if ($_ -match '^\s*-r\s+(\S+)') { Expand (Split-Path $matches[1] -Leaf) } else { $_ } } }
  Expand "prod.txt" | Where-Object { $_ -notmatch '^\s*#' -and $_.Trim() -ne '' } | Set-Content backend\requirements.txt -Encoding ascii
  ```
  Debe quedar una sola línea de `torch` (`torch==2.15.0+cpu`) y la línea
  `--extra-index-url https://download.pytorch.org/whl/cpu`.
- `backend/.python-version` = `3.11`. Railway usa la 3.11.18, que es compatible.
- Variables del backend en Railway:
  - `DJANGO_SECRET_KEY`, `DJANGO_DEBUG=False`, `DEBUG=False`;
  - `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `CORS_ALLOWED_ORIGINS`, `FRONTEND_URL`,
    `DRF_NUM_PROXIES=1`;
  - `DATABASE_URL` y `DB_*` (referencias a Postgres);
  - `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `OLLAMA_BASE_URL` (vacía).
  - **No hay AWS ni Gemini en producción, a propósito.** Si una nueva variable de entorno
    es obligatoria, **documéntala** en el README y avisa a Ignacio: él la carga en
    Railway, el agente no tiene acceso.
- La base de producción se restauró desde un dump de la base local. Al restaurarla tenía:
  2.247 reportes, 51.565 cuentas, 54 empresas y 11 usuarios.
- **Archivos media (PDF) NO están en producción.** La carpeta `backend/media` está en el
  `.gitignore`. En producción, la Revisión muestra "El PDF descargado no está disponible
  en el servidor" con un enlace al PDF en el sitio de la BBV. Ese fallback es aceptable
  (ver T-10).
- Crédito de prueba de Railway: unos USD 4. Ignacio lo vigila.

### 1.5 Datos y cifras de referencia
- Reportes: **2.247** en total = **2.013 PROCESADO + 233 ERROR + 1 REVISION** (la que
  queda en revisión es MSC 2025-T3).
- **51.565** cuentas extraídas, 54 empresas registradas, 19 sectores.
- Hallazgos (Anexo Six Sigma del informe): **198** en total = VARIACION_ATIPICA 79 +
  TOTAL_FALTANTE 64 + ACTIVO_NEGATIVO 41 + HUECO_SERIE 14. Descuadres contables: **0**.
- Six Sigma: **DPMO 3.842 → nivel sigma 4,17**; p̄ = 0,00384; ningún trimestre fuera de
  control (máximo 2015-T2: 0,0102, con LCS 0,0109).
- **Ignacio autorizó que estas cifras cambien en el sistema** (por ejemplo, al
  reclasificar errores o reintentar descargas). En la defensa dirá que se hicieron más
  pruebas. Aun así, **nunca hay que inventar ni interpolar datos.**
- Huecos verificados a mano en bbv.com.bo: **SOF (Granja Avícola Integral Sofía) 2022-T1 y
  2022-T2 NO existen en la BBV.** 2022-T3 sí existe y está procesado (activo 1.548.808,
  pasivo 884.167, patrimonio 664.641, en miles de Bs).

### 1.6 Usuarios
- Cuentas reales de Ignacio (Gmail): ignaciozarate.dev (Administrador), zarateignaciorussel
  (Analista), zignacio170 (Auditor) e izaratejamachi (Inversionista). Tienen contraseña de
  demo y también login con Google.
- Otras cuentas: admin@bbv.com (superusuario de respaldo),
  centro.investigacion.estudiantil@gmail.com y la de Unifranz, que solo entran con Google.
- Cuentas de prueba: `admin.demo`, `analista.demo`, `auditor.demo` e
  `inversionista.demo` (@gedecon.test). Sus contraseñas están en el `.env` local, en
  `DEMO_PASSWORD_*`. **Están también en producción y se conservan a propósito**, para que
  el jurado pueda probar el sistema.
- Google OAuth está en modo **"Prueba"**: solo pueden entrar con Google los 5 correos
  cargados como usuarios de prueba en Google Cloud. No cambiar esto.

### 1.7 Estándar visual (obligatorio en todo cambio de interfaz)
- Paleta: `#0E2A4F` (fondo oscuro), `#1D5F9E` (primario), `#2F80C4`, `#7FA7CF`. Colores
  corregidos para cumplir AA: `#7F5A10` (dorado sobre fondo claro), `#566477`, `#4A96D6`.
- **WCAG AA en el tema claro y en el oscuro.** Toda pantalla tocada se verifica en ambos.
- Toda la interfaz en **español**. Números en formato **es-BO** (coma decimal, punto de
  miles) usando el formateador centralizado `formatoBolivia.ts`. Nunca `toFixed` suelto
  en pantalla.
- Componente `KpiCard` unificado para los KPIs de todos los roles.
- Sin eyebrow del rol sobre los títulos. Sin restos de TailAdmin.
- Los datos que se muestran **siempre vienen del backend**. Nada de números de ejemplo.

---

## 2. Reglas obligatorias para el agente

1. **Un solo agente a la vez** en esta carpeta. Si detectas cambios sin commitear que no
   son tuyos, **detente y repórtalo**; no los sobrescribas ni los descartes.
2. **Antes de cada push a `feat/pipeline-v2`**, en este orden:
   - backend: `cd backend; .\venv\Scripts\python -m pytest -q` (todo en verde);
   - `.\venv\Scripts\python manage.py makemigrations --check --dry-run` (no deben faltar
     migraciones);
   - frontend: `cd frontend; npx tsc --noEmit; npm run build` (sin errores; los 3 avisos
     de CSS "Unexpected )" vienen de la plantilla y se ignoran).

   Si algo falla, no pushees.
3. **Un commit por tarea**, con mensajes del tipo `feat(...)`, `fix(...)`, `build(...)`,
   `docs(...)`, en español.
4. **Nunca commitear secretos.** `.env`, contraseñas, claves de API y URL de base de datos
   nunca van al repo ni al chat.
5. **Migraciones:**
   - numerarlas siguiendo la última existente de cada app (en `financials`, hoy hay
     `0006_verificacion_cuentas` y posiblemente `0007_diagnostico_error`);
   - no editar migraciones ya pusheadas;
   - no renombrar migraciones ya aplicadas en producción;
   - solo migraciones que no destruyan datos (agregar columnas con valor por defecto o
     null=True).
6. **No ejecutar nada contra la base de producción.** Ni comandos de diagnóstico, ni
   scripts, ni borrados. Solo la base local. Producción cambia únicamente por el deploy
   (migraciones).
7. **No borrar datos ni registros de auditoría o bitácora.** No agregar botones de
   borrado en Auditoría.
8. **Verificación visual:** después de cada cambio de interfaz, abre la app local
   (`http://localhost:5173`, backend en `http://localhost:8000`) y revisa la pantalla en
   los temas claro y oscuro, con el rol que corresponda. Si no puedes abrir un navegador,
   **dilo explícitamente** en el reporte de cada tarea.
9. No cambiar la configuración de despliegue (`requirements.txt`, `.python-version`, el
   start command o las variables) sin una razón explicada. Si cambias dependencias,
   regenera `requirements.txt` (sección 1.4).
10. No hacer `npm audit fix --force`.
11. Al terminar cada bloque, **actualiza `HANDOFF_PROYECTO_BBV.md`**: qué se hizo, con qué
    commits, qué falta. Haz commit y push. Si tu sesión puede cortarse, hazlo antes.

---

## 3. Paso 0 — Diagnóstico del estado (OBLIGATORIO antes de editar)

El trabajo quedó **a mitad de camino** cuando se cortó la sesión anterior. Ejecuta y
reporta:

```powershell
git status
git branch -a
git log --oneline -20
git stash list
git diff --stat
cd backend; .\venv\Scripts\python manage.py showmigrations financials; cd ..
```

Interpreta así:

| Situación | Qué significa | Qué hacer |
|---|---|---|
| `git log` muestra un commit de P3 (asistente de carga, `feat(...)`) en `feat/pipeline-v2` | P3 integrado ✅ | Nada |
| Hay `backend/apps/financials/migrations/0007_diagnostico_error.py` **sin commitear** + cambios en `models.py`, `services/ingestion/diagnostico_errores.py`, `bbv_downloader.py`, `GrillaPeriodos.tsx`, modal de hallazgos | Tarea T-1 (ítem 7c) a medias | Continuar T-1 sobre esos cambios. No descartarlos |
| Existe un stash `7c-diagnostico-wip` | El avance de 7c quedó guardado sin aplicar | `git stash show -p` para revisarlo, luego `git stash pop`. Si hay conflicto con una 0006, renombrar la migración del diagnóstico a `0007_diagnostico_error` con dependencia en `0006_verificacion_cuentas` |
| Hay un parche guardado de `GrillaPeriodos.tsx` (la sesión anterior dijo que lo guardó como parche para reaplicarlo con 7c) | Cambio de UI del reintento pendiente | Buscar archivos `.patch` en la raíz o en `scratch/`. Aplicarlo con `git apply` dentro de T-1 |
| Ya existe un commit de 7c pusheado | T-1 hecho | Verificar contra la checklist de T-1 y pasar a T-2 |
| `showmigrations` muestra una migración aplicada en local que no existe en el código | Desfase local | Reportarlo. No tocar `django_migrations` a mano sin consultar |

**Reporta este diagnóstico y espera confirmación** si algo no encaja con la tabla.

---

## 4. Lo que YA está hecho (no rehacer)

- **Adenda de gráficas de la ficha de empresa:**
  - composición corregida (pasivo + patrimonio apilados = activo);
  - se quitaron los gráficos 3D;
  - radar sectorial con "puntaje 0–100" y barras 2D con ranking;
  - texto de Salud financiera generado por reglas, y "¿Cómo se calcula?" desde
    `GET /api/salud-financiera/metodologia/`;
  - formato es-BO;
  - "Índice GEDECON" en lugar de "AA+";
  - tarjeta Pasivo total;
  - historial de reportes con columnas Estado y Hallazgos;
  - hallazgos marcados sobre el histórico, con corte en los huecos;
  - endpoint `GET /api/empresas/<id>/hallazgos/`.
- **Ítem 0:**
  - test inestable del "742" corregido;
  - settings de producción;
  - whitenoise y gunicorn;
  - el pipeline corre en un hilo en segundo plano, con su estado en la base;
  - torch CPU;
  - README con ejecución local y variables.
- **P0 (1–7b):**
  - cancelar el pipeline funciona al instante y no se encolan periodos no publicados;
  - "Invalid Date" corregido;
  - sin papelera en Auditoría;
  - comparativa sectorial con formato y sin empresas vacías;
  - bienvenida centrada (2,5 s);
  - sin eyebrow de rol;
  - KPI del inversionista corregido;
  - Recomendaciones con categorías "Perfil sólido / Favorable / Neutral / Precaución /
    Riesgo alto" y aviso de que no es una recomendación de inversión;
  - el contador de hallazgos ya no abre una pantalla vacía.
- **P1 (8–16):**
  - `KpiCard` unificado, con el admin en filas de 4 + 3;
  - "+ Crear usuario" a la derecha;
  - scrollbars;
  - sin "Volver" en la ficha;
  - "Modelo de proyección" renombrado a **"Validación del modelo"** (solo admin, sin
    selector de empresa);
  - switches del perfil sincronizados;
  - exportación quitada del dashboard del inversionista;
  - cobertura por sector en barras horizontales;
  - gráfica del pipeline con la serie "No publicado aún".
- **P3 (asistente de carga en 4 pasos):**
  - selección → descarga y extracción → verificación → resultado;
  - aprobación automática de los periodos que cuadran sin hallazgos;
  - cola de Revisión con badge;
  - "Ver extracción" en solo lectura para los reportes procesados;
  - trazabilidad en la bitácora;
  - migración `0006_verificacion_cuentas`.
- **Despliegue en Railway** funcionando, con la base restaurada.

---

## 5. TAREAS PENDIENTES (en este orden)

### T-1 · Ítem 7c — Reintento de periodos fallidos + diagnóstico de errores · **URGENTE**
Puede estar a medias (ver Paso 0). Requisitos completos:

1. **Reintento en el asistente del Pipeline (paso 1, grilla de periodos):**
   - Los periodos en estado ERROR ("Falló antes") deben poder **seleccionarse para
     reintentar**: chip ámbar con el texto "Reintentar".
   - Hoy aparecen pero dice "Se procesarán 0 periodos": eso es el bug.
   - "Ya procesado" sigue omitido. "No publicado aún" (periodo cuya fecha de cierre más
     el plazo de publicación no pasó) sigue deshabilitado.
   - Nuevo estado **"No publicado por la BBV"** (ver punto 2): chip gris deshabilitado,
     con tooltip "La BBV no publicó este documento".
2. **Diagnóstico de los reportes en ERROR:**
   - Un comando de management (por ejemplo `python manage.py diagnosticar_errores`) y una
     acción de admin.
   - Para cada reporte en ERROR, hace una petición **HEAD** (timeout de 10 s, sin
     reintentos en bucle; si HEAD no está permitido, GET con `stream=True`, cerrando la
     conexión) a la URL del PDF en la BBV. El patrón de URL ya está implementado en
     `backend/services/ingestion/bbv_downloader.py`. Ejemplo real:
     `https://www.bbv.com.bo/EEFF2/SOF/Estados%20Financieros%20Trimestrales/Gestion%202022/Trimestre%203/202209_SOF_EEFF_BG.PDF`.
   - Clasifica en el campo `diagnostico_error`:
     - `NO_PUBLICADO_BBV`: 404 o no existe;
     - `REINTENTABLE`: 200, el PDF existe y la falla fue del pipeline;
     - `INDETERMINADO`: timeout o error de red.

     Guarda también `fecha_diagnostico_error`.
   - Al terminar imprime los conteos por categoría.
   - **Ejecutarlo solo en la base local.** No en producción.
   - **Caso de prueba conocido:** SOF 2022-T1 y 2022-T2 deben quedar como
     `NO_PUBLICADO_BBV`.
3. **KPIs y gráficas:**
   - En el Pipeline, el Dashboard admin y Auditoría, los reportes `NO_PUBLICADO_BBV` no
     cuentan como "error del pipeline". Se muestran aparte, como "No publicado por la BBV"
     (gris).
   - El estado en la base no cambia (sigue ERROR). Solo cambia cómo se presenta,
     agrupando por `diagnostico_error`.
4. **Modal "Hallazgos de la serie"** (ficha de empresa → contador de hallazgos):
   - Detalle legible: "Patrimonio total pasó de 264.464 a 463.966 (+75,4 %)" en lugar de
     "total_patrimonio pasó de 264464.0 a 463966.0: 75.44 %". Hay que mapear
     `total_activo` → "Activo total", `total_pasivo` → "Pasivo total" y
     `total_patrimonio` → "Patrimonio total", con números en es-BO.
   - Para HUECO_SERIE, la columna Valor muestra "1 trimestre faltante" / "2 trimestres
     faltantes" en lugar de "1,00" / "2,00".
5. **Tests:**
   - un periodo en ERROR se puede seleccionar y reintentar;
   - la clasificación HEAD con `requests` simulado: 404 → NO_PUBLICADO_BBV, 200 →
     REINTENTABLE, timeout → INDETERMINADO;
   - los KPIs excluyen NO_PUBLICADO_BBV de los errores;
   - el formato del detalle del hallazgo.
6. **Reporte final de T-1:** conteos del diagnóstico en local y **al menos 3 periodos
   REINTENTABLES concretos** (empresa + periodo). Ignacio los necesita para la demo, y
   conviene probar uno en local con el asistente completo (pasos 1 a 4).

### T-2 · Proteger aprobar y rechazar en el backend · 10 min
- Los endpoints de **aprobar** y **rechazar** un reporte solo aceptan reportes en estado
  **REVISION**. En cualquier otro estado devuelven **409** con el mensaje "Solo se pueden
  aprobar o rechazar reportes en revisión. Para corregir un reporte procesado, use
  Reprocesar en Auditoría."
- En el frontend, si llega un 409, mostrar ese mensaje en un toast.
- Test: no se puede rechazar un reporte PROCESADO.

### T-3 · Cifra única de emisores · 20 min
Hoy hay tres cifras distintas:
- la landing dice "**50** emisores analizados";
- el admin dice "54 empresas · **54** con reportes procesados";
- el informe dice 50 emisores activos.

Hay que definir en el backend **una sola consulta**: empresas con al menos un reporte
PROCESADO (o la definición que ya use el informe; revisar `empresa.activo` y los
reportes). Usarla en la landing, el admin, el analista y el inversionista. Reportar a
Ignacio el número resultante y en qué pantallas aparece.

### T-4 · P2-21 · Panel de control de calidad (Six Sigma) en Auditoría · ALTA prioridad para la defensa
Auditoría de procesos hoy repite la tabla de Reportes. P3 ya agregó la línea de tiempo por
reporte. Falta:
- **KPIs, calculados en el backend** (un endpoint nuevo, por ejemplo
  `GET /api/auditoria/calidad/`): reportes evaluados, defectos (hallazgos), oportunidades
  (cuentas evaluadas), **DPMO**, **nivel sigma**, tasa de error y tiempo medio de
  procesamiento.
  - Fórmulas: DPMO = defectos / oportunidades × 1.000.000. Nivel sigma =
    `NormalDist().inv_cdf(1 − DPMO/1e6) + 1,5` (convención de desplazamiento 1,5σ).
  - **Con los datos originales, las cifras eran DPMO 3.842 y sigma 4,17.** Si T-1 cambia
    la base de errores, las cifras pueden variar. Reportarlo; no forzar el resultado.
- **Gráfica p por trimestre:** proporción de defectos por trimestre, con línea central p̄
  y límites LCS/LCI = p̄ ± 3·√(p̄(1−p̄)/nₜ), donde LCI no baja de 0. Marcar los puntos
  fuera de control.
- **Pareto de hallazgos:** barras por tipo (VARIACION_ATIPICA, TOTAL_FALTANTE,
  ACTIVO_NEGATIVO, HUECO_SERIE) ordenadas de mayor a menor, con la línea de % acumulado.
- **Tabla filtrable** por fecha, etapa en que falló, tipo de hallazgo y empresa. Cada fila
  abre el detalle con la línea de tiempo.
- **Exportar PDF y Excel** del informe de calidad, con la fecha, los filtros aplicados y
  el usuario que lo generó.
- Visible para Administrador y Auditor.
- Tests de las fórmulas con un dataset pequeño de resultado conocido.

### T-5 · P2-17 · Dashboard del inversionista
- KPIs con `KpiCard`: Empresas en seguimiento · Emisores con datos (la cifra de T-3) ·
  Último periodo publicado · Sectores.
- **Top 5 mayor crecimiento** y **Top 5 menor crecimiento** del patrimonio (variación
  interanual del último periodo disponible frente al mismo trimestre del año anterior),
  con sparkline y clic a la ficha. Excluir las empresas sin el periodo de comparación.
- Gráfica: evolución del patrimonio agregado por sector (líneas, top 5 sectores).
- "Perfiles destacados": las 4 de mayor Índice GEDECON, con la misma tarjeta de
  Recomendaciones.
- Si el seguimiento está vacío, mostrar 3 sugerencias con botón "Seguir".
- **El seguimiento (watchlist) debe guardarse en el BACKEND por usuario**, no en
  `localStorage`. Hoy dice "guardado en este equipo" y en la demo desde otra PC aparecerá
  vacío. Requiere un modelo y una migración nuevos (por ejemplo `Seguimiento(usuario,
  empresa, created_at)`, único por par) y endpoints GET/POST/DELETE.

### T-6 · P2-18 · Tarjetas de "Empresas y seguimiento" (inversionista)
Cada tarjeta debe tener:
- nombre, código **sin repetir** (hoy dice "CMI · CMI") y sector;
- patrimonio del último periodo y su variación % (▲ verde / ▼ rojo);
- sparkline de 8 trimestres;
- Índice GEDECON 0–100 en estrellas o barra;
- chips de liquidez y endeudamiento con semáforo;
- último periodo reportado;
- botón Seguir / Siguiendo, persistente con T-5.

Orden por defecto: índice descendente. Filtros: sector, "solo con datos", "solo
seguidas". Estética de terminal financiera, sobria, con la paleta del sistema.

### T-7 · P2-19 · Recomendaciones (inversionista)
Las categorías ya están corregidas. A cada tarjeta le falta:
- índice y estrellas;
- **2–3 fundamentos concretos** con su comparación sectorial, por ejemplo "Liquidez 1,8×
  (sector 1,3×)", "Endeudamiento 42 % (sector 55 %)" o "Patrimonio +12 % interanual";
- sparkline;
- enlace a la ficha.

También: filtro por categoría y orden. Verificar que el índice no se sature (antes
muchas empresas salían 100/100): debe discriminar dentro de cada sector, y las entidades
financieras se comparan solo con su sector. Mantener el aviso de que no es una
recomendación de inversión.

### T-8 · P2-20 · Página de Indicadores (analista e inversionista)
- Sin empresa elegida, hoy solo hay un selector en una página vacía. Reemplazarlo por un
  **buscador con autocompletado** más accesos rápidos (empresas recientes o seguidas) y
  una vista inicial útil: un ranking sectorial del indicador elegido.
- Título unificado: "Indicadores financieros" en ambos roles.
- Reemplazar "Toolkit Financiero" y "entidad" por "empresa".

### T-9 · Detalles visuales menores
- Panel del administrador: los botones de exportar (PDF, Excel, CSV) se parten en dos
  líneas junto al título. Deben ir en una sola fila alineada a la derecha, o en un menú
  "Exportar ▾" si no caben.
- Revisar que ninguna pantalla muestre números sin formato es-BO.

### T-10 · (OPCIONAL) PDF en producción
Hoy la Revisión en producción muestra un enlace a la BBV como respaldo, y es aceptable
para la demo. Mejora opcional, **solo si sobra tiempo**: en la vista de Revisión, cuando el
archivo local no existe, mostrar el PDF directamente desde la URL de la BBV en el visor
(iframe u objeto), si la BBV lo permite por CORS o X-Frame-Options. Si no lo permite,
dejar el enlace como está. **No** subir los PDF al repositorio.

### T-11 · (OPCIONAL) Alta de usuarios segura y correo — no empezar sin pedírselo a Ignacio
- **U1:** contraseña temporal generada y mostrada una sola vez; flag
  `debe_cambiar_password` que obliga a cambiarla en el primer ingreso; "Restablecer
  contraseña" en Gestión de usuarios; bitácora sin guardar contraseñas.
- **U2:** enlace de activación de un solo uso, válido 48 h, enviado por una API HTTPS
  (Resend o Brevo; no SMTP).
- **U3:** si alguien entra con Google con el mismo correo de un usuario existente, se
  vincula a esa cuenta y conserva el rol. Un usuario nuevo por Google recibe el rol
  Inversionista.

### T-12 · Verificación final en producción (la hace Ignacio, el agente prepara la lista)
Después del último push, y cuando Railway termine el deploy, verificar en
`https://frontend-production-43d1b4b3.up.railway.app`:
1. Login con correo y contraseña en los 4 roles. Login con Google con una cuenta real.
2. Dashboard de cada rol: cifras reales y sin errores en la consola (F12).
3. Ficha de una empresa: histórico, hallazgos, salud, comparación sectorial, "Realizar
   proyección".
4. Pipeline: el asistente muestra el paso 1 y la grilla. No ejecutar cargas en
   producción salvo en la demo.
5. Revisión: abre y muestra el enlace al PDF de la BBV.
6. Auditoría con el panel de calidad (T-4) y la exportación.
7. Respaldos, Bitácora y Validación del modelo cargan.
8. Tema claro y oscuro.

### T-13 · (Viernes 11/12) Pasar a `main`
Cuando todo esté estable:
1. Pull Request `feat/pipeline-v2` → `main` y merge.
2. En Railway, cambiar en **backend** y **frontend** la rama conectada a `main` (Settings
   → Source → Branch). Ignacio lo hace a mano.
3. Después del viernes, **no pushear nada a `main`** que no se haya probado en local.

---

## 6. Guion corto para la demo del sábado (referencia para Ignacio)

1. Landing → "Ingresar al sistema" → login como Administrador. Aparece la bienvenida
   centrada.
2. Panel del administrador: 2.247 reportes, procesados, en revisión y con error, más las
   exportaciones.
3. Ficha de empresa, por ejemplo Granja Avícola Integral Sofía:
   - histórico con el **hueco 2022-T1/T2**: "la BBV no los publicó; el sistema no inventa
     datos";
   - hallazgos;
   - salud financiera con "¿Cómo se calcula?";
   - "Realizar proyección" con la red neuronal.
4. Pipeline: asistente de 4 pasos. **Reintentar un periodo REINTENTABLE** (de la lista de
   T-1) y mostrar descarga → verificación → aprobación.
5. Revisión: ecuación contable, aprobar o editar, y la bitácora.
6. Auditoría → panel de calidad Six Sigma (DPMO, sigma, gráfica p, Pareto) → exportar
   PDF.
7. Cambiar a Inversionista: dashboard, seguimiento, recomendaciones con aviso legal.
8. Si el jurado quiere probar: las cuentas `*.demo@gedecon.test`, o crear un usuario con
   correo y contraseña desde Gestión de usuarios.

Frases clave:
- "El sistema no rechaza un dato solo por ser atípico: lo marca para revisión humana."
- "Un reporte aprobado no se rechaza directamente: se reprocesa y queda en auditoría."
- "Los errores de descarga se clasifican: si la BBV no publicó el documento, no es una
  falla del pipeline."

---

## 7. Después del sábado (seguridad — lo hace Ignacio)

- Borrar el proyecto de Railway completo, o al menos quitar el acceso público TCP de
  Postgres. La URL de la base quedó expuesta en capturas.
- **Desactivar las claves de AWS** del `.env` local (IAM → Access keys). Quedaron
  expuestas en el chat.
- Rotar el secreto del cliente OAuth de Google y la `DJANGO_SECRET_KEY`.
- Si se sigue usando: regenerar `requirements.txt` siempre que cambie `prod.txt`.

---

## 8. Formato de reporte que debe entregar el agente al terminar cada tarea

```
Tarea: T-x — <nombre>
Commits: <hash> <mensaje>
Tests backend: N pasando (nuevos: k) | makemigrations --check: OK
Frontend: tsc OK | build OK
Verificado en navegador: <pantallas, rol, tema claro/oscuro> | NO verificado: <qué y por qué>
Migraciones nuevas: <nombre> (se aplicará sola en Railway)
Variables de entorno nuevas: <ninguna | lista para que Ignacio las cargue>
Pendiente / riesgos: <...>
```
