<div align="center">
  <img src="frontend/public/images/logo/logo.svg" alt="BBV Inversiones" width="200"/>
  <h1>BBV Inversiones</h1>
  <p><strong>Sistema de Análisis Financiero con IA</strong></p>
  <p>Plataforma inteligente para el análisis, proyección y recomendación de inversiones<br/>basada en información histórica de empresas registradas en la Bolsa Boliviana de Valores.</p>
</div>

---

## Características principales

- **Autenticación JWT + Google OAuth** — Inicio de sesión seguro con tokens de acceso/refresco y soporte para cuentas de Google.
- **RBAC con 4 roles** — Administrador, Analista, Auditor e Inversionista con permisos granularmente diferenciados.
- **Pipeline ETL automatizado** — Descarga, parseo y procesamiento de reportes financieros desde la BBV (PDF → datos estructurados).
- **Recomendaciones por salud financiera** — Puntaje de salud financiera (liquidez, endeudamiento, crecimiento patrimonial y solvencia) que ordena las empresas recomendadas.
- **Proyección financiera con red neuronal** — Proyección a 4 trimestres con bandas de incertidumbre por empresa y por sector, panel de validación (predicho vs. real) y reentrenamiento campeona/retadora. Reemplaza al antiguo simulador SVM, que se retiró.
- **Asistente financiero Gemini** — Chat interactivo con Gemini 2.5 Flash para consultas sobre empresas, indicadores y el mercado.
- **Dashboards dinámicos** — Visualización interactiva de indicadores financieros, históricos y proyecciones con Recharts y ApexCharts.
- **Registro de auditoría** — Trazabilidad completa de acciones críticas realizadas en el sistema.
- **API REST documentada** — Documentación interactiva vía Swagger y Redoc.

## Tecnologías utilizadas

### Backend
| Tecnología | Versión |
|---|---|
| Python | 3.12 |
| Django | 5.2.12 |
| Django REST Framework | 3.17.1 |
| PostgreSQL | 16+ |
| djangorestframework-simplejwt | 5.5 |
| django-allauth | 65.4 |
| dj-rest-auth | 7.2 |
| django-filter | 24.3 |
| drf-spectacular | 0.29 |
| django-cors-headers | 4.9 |
| Celery | — |

### Frontend
| Tecnología | Versión |
|---|---|
| React | 19 |
| TypeScript | 5.7 |
| Vite | 6.1 |
| Tailwind CSS | 4.0 |
| Axios | 1.14 |
| Recharts | 3.8 |
| ApexCharts | 4.1 |
| Framer Motion | 12 |
| React Router | 7 |
| React Dropzone | 14 |

### Machine Learning e IA
| Tecnología | Propósito |
|---|---|
| PyTorch (CPU) | Red neuronal de la proyección financiera (`requirements/ml.txt`) |
| NumPy / Pandas | Procesamiento de datos financieros |
| Google Gemini 2.5 Flash | Chat asistente financiero |

### Infraestructura y herramientas
| Herramienta | Uso |
|---|---|
| PostgreSQL | Base de datos principal |
| Graphviz | Generación de diagramas ER (opcional) |
| Pytest | Tests del backend |
| Black / isort / flake8 | Formateo y linting |
| Docker | Contenedores para despliegue |

## Requisitos previos

- **Python** 3.12 o superior
- **Node.js** 18 o superior
- **PostgreSQL** 16 o superior
- **Graphviz** (opcional) — para generar diagramas entidad-relación
- **Gemini API Key** (opcional) — para el asistente financiero ChatBBV

## Ejecutar en local

### Backend (Django)

```bash
cd backend
python -m venv venv
venv\Scriptsctivate            # Linux/macOS: source venv/bin/activate
pip install -r requirements/dev.txt
pip install -r requirements/ml.txt   # opcional: solo para reentrenar la red neuronal
```

Crear `backend/.env` con al menos `DJANGO_DEBUG=True` y las variables `DB_*`
(ver [Variables de entorno](#variables-de-entorno)). Después:

```bash
python manage.py migrate
python manage.py seed_roles
python manage.py runserver          # http://127.0.0.1:8000
```

### Restaurar la base de datos

Con un volcado de PostgreSQL (recomendado, conserva todo tal cual):

```bash
createdb -U postgres bbv_inversiones
pg_restore -U postgres -d bbv_inversiones --no-owner bbv_inversiones.dump
python manage.py migrate            # aplica las migraciones posteriores al volcado
```

Con un respaldo JSON generado por la aplicación (`scripts/backups/`):

```bash
python manage.py migrate
python manage.py restore_db ../scripts/backups/<archivo>.json --force
```

Los PDF de los reportes no están en la base: se guardan en `MEDIA_ROOT/pdfs`
(por defecto `backend/media/pdfs`). Copiar esa carpeta para que funcionen
"Ver PDF" y la Revisión.

### Frontend (React + Vite)

```bash
cd frontend
npm install
npm run dev                         # http://localhost:5173
```

Sin `VITE_API_URL`, el frontend llama a `/api/` y Vite lo redirige al Django
local (proxy en `vite.config.ts`).

### Pruebas

```bash
cd backend && venv\Scripts\python -m pytest -q
cd frontend && npm run build        # tsc + build
```

## Despliegue (Railway)

Dos servicios desde este repositorio y una base PostgreSQL administrada.

- **Backend** (raíz `backend/`):
  - Instalación: `pip install -r requirements/prod.txt`
  - Arranque:
    `python manage.py migrate && python manage.py collectstatic --noinput && gunicorn core.wsgi --bind 0.0.0.0:$PORT --timeout 120 --workers 2`
  - Volumen montado en `/data` con `MEDIA_ROOT=/data/media` y `BACKUPS_DIR=/data/backups`:
    el disco del contenedor se borra en cada despliegue.
- **Frontend** (raíz `frontend/`):
  - Build: `npm ci && npm run build` (con `VITE_API_URL` definida al momento del build).
  - Arranque: `npm start` (sirve `dist/` con fallback de SPA en `$PORT`).

El pipeline corre en un hilo del proceso web y guarda su avance en la base
(`ejecucion_pipeline`), así que la petición no queda abierta mientras descarga.

## Variables de entorno

Ninguna variable lleva valores secretos en el repositorio. Las de `DJANGO_*`
también se aceptan sin el prefijo (`DEBUG`, `ALLOWED_HOSTS`,
`CSRF_TRUSTED_ORIGINS`, `CORS_ALLOWED_ORIGINS`); si están las dos, gana la
que tiene prefijo.

### Backend

| Variable | Obligatoria en producción | Descripción |
|---|---|---|
| `DJANGO_DEBUG` / `DEBUG` | No (por defecto `False`) | `True` solo en desarrollo. |
| `DJANGO_SECRET_KEY` | Sí | Clave de Django; larga y aleatoria. |
| `DJANGO_ALLOWED_HOSTS` / `ALLOWED_HOSTS` | Sí | Dominios del backend, separados por comas. |
| `DJANGO_CORS_ALLOWED_ORIGINS` / `CORS_ALLOWED_ORIGINS` | Sí | Origen del frontend, con `https://`. |
| `DJANGO_CSRF_TRUSTED_ORIGINS` / `CSRF_TRUSTED_ORIGINS` | No | Por defecto, los mismos orígenes de CORS. |
| `FRONTEND_URL` | Sí | URL pública del frontend (callback del login con Google). |
| `DRF_NUM_PROXIES` | Sí | Proxies delante de la app; en Railway, `1`. |
| `DATABASE_URL` | Sí (o las `DB_*`) | Cadena de conexión de PostgreSQL; tiene prioridad sobre `DB_*`. |
| `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` | Si no hay `DATABASE_URL` | Conexión por partes. |
| `DB_CONN_MAX_AGE` | No (60) | Segundos que se reutiliza una conexión. |
| `MEDIA_ROOT` | Recomendada | Carpeta de PDF y fotos; en Railway, el volumen (`/data/media`). |
| `BACKUPS_DIR` | Recomendada | Carpeta de respaldos JSON (`/data/backups`). |
| `STATIC_ROOT` | No | Destino de `collectstatic` (por defecto `backend/static`). |
| `DJANGO_SECURE_SSL_REDIRECT` | No (`True`) | Redirección a HTTPS. |
| `DJANGO_SECURE_HSTS_SECONDS` | No (3600) | Duración de HSTS. |
| `JWT_ACCESS_TOKEN_MINUTES` | No (30) | Vida del token de acceso. |
| `OLLAMA_BASE_URL`, `OLLAMA_MODEL`, `OLLAMA_TIMEOUT` | No | Asistente con Ollama; sin ellas responde la plantilla con datos reales. |
| `DJANGO_SIN_DOTENV` | No | `1` para ignorar `backend/.env` (pruebas). |

### Frontend (se leen al compilar)

| Variable | Descripción |
|---|---|
| `VITE_API_URL` | URL de la API, p. ej. `https://<backend>.up.railway.app/api/`. |
| `VITE_GOOGLE_CLIENT_ID` | Client ID de Google OAuth. |

## Estructura del proyecto

```
bbv-inversiones/
├── backend/
│   ├── core/                  # Configuración Django (settings, urls, wsgi, asgi)
│   ├── api/                   # API REST (views, serializers, routers, urls)
│   ├── apps/
│   │   ├── accounts/          # Gestión de usuarios y autenticación
│   │   ├── analytics/         # Indicadores, proyección financiera y recomendaciones
│   │   ├── audit/             # Registro de pistas de auditoría
│   │   ├── financials/        # Empresas, sectores y reportes financieros
│   │   ├── ingestion/         # Gestión del pipeline de ingesta
│   │   └── processing/        # Procesamiento de datos financieros
│   ├── services/
│   │   ├── ai/                # Agentes de IA (chat, riesgo, recomendación)
│   │   ├── analytics/         # Motores de puntuación, tendencias e indicadores
│   │   ├── ingestion/         # Pipeline ETL (descarga, parseo, limpieza)
│   │   └── security/          # JWT, OAuth y permisos
│   ├── data/                  # Datos sin procesar, procesados y semillas
│   ├── requirements/          # Dependencias (base, dev, prod)
│   └── manage.py
├── frontend/
│   ├── src/
│   │   ├── api/               # Cliente Axios e integración con backend
│   │   ├── components/        # Componentes reutilizables (UI, charts, tables)
│   │   ├── context/           # Contextos de React (sidebar, tema)
│   │   ├── hooks/             # Hooks personalizados
│   │   ├── layout/            # Estructura de la aplicación (header, sidebar)
│   │   ├── pages/             # Páginas por módulo (Auth, Dashboard, Charts)
│   │   ├── icons/             # Iconos SVG del sistema
│   │   ├── App.tsx            # Componente raíz con rutas
│   │   └── main.tsx           # Punto de entrada
│   ├── public/images/         # Recursos gráficos
│   ├── vite.config.ts
│   └── package.json
├── docs/                      # Documentación del proyecto
├── scripts/                   # Scripts de despliegue y mantenimiento
└── docker/                    # Configuración Docker
```

## Roles del sistema

| Rol | Permisos |
|---|---|
| **Administrador** | Acceso completo al sistema. Gestión de usuarios, empresas, roles y configuración global. |
| **Analista** | Visualización y análisis de datos financieros. Acceso a indicadores, proyección financiera y reportes. No puede modificar usuarios ni roles. |
| **Auditor** | Acceso de solo lectura a todas las entidades del sistema. Visualización de pistas de auditoría. |
| **Inversionista** | Visualización de empresas, indicadores públicos y recomendaciones. Acceso a la proyección financiera y al chat financiero. |

## API endpoints

| Grupo | Endpoints | Descripción |
|---|---|---|
| **Autenticación** | `POST /api/auth/login/`, `/logout/`, `/token/refresh/`, `/password/reset/` | Inicio de sesión JWT, cierre, refresco de token y recuperación de contraseña. |
| **Google OAuth** | `POST /api/auth/google/` | Autenticación mediante cuenta de Google. |
| **Usuarios** | `GET/POST/PUT/DELETE /api/usuarios/` | CRUD de usuarios del sistema (solo administradores). |
| **Perfil** | `GET/PUT /api/accounts/me/` | Visualización y edición del perfil del usuario autenticado. |
| **Empresas** | `GET/POST/PUT/DELETE /api/empresas/` | CRUD de empresas registradas en la BBV. Filtro por sector. |
| **Sectores** | `GET /api/sectores/` | Listado de sectores económicos. |
| **Reportes** | `GET/POST/PUT/DELETE /api/reportes/` | Reportes financieros por empresa, gestión y trimestre. |
| **Indicadores** | `GET /api/indicadores/` | Indicadores financieros calculados por empresa. |
| **Recomendaciones** | `GET /api/recomendaciones/` | Recomendaciones basadas en el puntaje de salud financiera. |
| **Proyección** | `GET /api/proyeccion/...` | Proyección financiera de la versión activa del modelo. Ver [Proyección financiera](#proyección-financiera). |
| **Dashboard** | `GET /api/dashboard/` | Datos agregados para la vista principal. |
| **Chat** | `POST /api/chat/` | Asistente financiero impulsado por Gemini. |
| **Documentación** | `GET /api/docs/`, `/api/redoc/`, `/api/schema/` | Swagger UI, Redoc y schema OpenAPI. |

La verificación biométrica facial (AWS Rekognition, `/api/biometrics/...`) se retiró: sus rutas responden 404 y el sistema ya no usa credenciales de AWS. El código anterior queda en el tag `v1-pre-defensa`.

### Proyección financiera

El simulador SVM (`/api/simulator/` y `/api/simulator/execute/`) se retiró: sus rutas responden 404 y la URL `/investor/simulations` del frontend redirige a `/proyeccion`. Lo reemplaza la Proyección financiera. Las simulaciones guardadas se conservan en la base de datos; el código anterior queda en el tag `v1-pre-defensa`.

Todos los endpoints requieren sesión. Los de lectura sirven el resultado precalculado de la versión activa del modelo y responden 404 si no hay versión activa o si no existe la empresa o el sector.

| Endpoint | Rol | Descripción |
|---|---|---|
| `GET /api/proyeccion/empresas/<codigo>/` | Cualquier rol | Historia real y proyección a 4 trimestres con bandas de una empresa (código BBV). |
| `GET /api/proyeccion/sectores/<id_sector>/` | Cualquier rol | Variación proyectada (%) por variable y horizonte de las empresas del sector. |
| `GET /api/proyeccion/validacion/` | Cualquier rol | Panel de validación (predicho vs. real): métricas agregadas y empresas. |
| `GET /api/proyeccion/validacion/<codigo>/` | Cualquier rol | Panel de validación de una empresa: series por variable y horizonte. |
| `GET /api/proyeccion/versiones/` | Cualquier rol | Historial de versiones del modelo (fecha, métricas, estado, quién la activó). |
| `POST /api/proyeccion/reentrenar/` | Solo Administrador | Lanza el reentrenamiento campeona/retadora en segundo plano. Responde 202 con el `id_ejecucion`. |
| `GET /api/proyeccion/reentrenamientos/<id>/` | Solo Administrador | Estado de una ejecución de reentrenamiento. |

## Pipeline ETL

El sistema incorpora un pipeline automatizado de extracción, transformación y carga para procesar los reportes financieros de la Bolsa Boliviana de Valores:

1. **Descarga** — `bbv_downloader.py` obtiene los archivos PDF desde las fuentes oficiales de la BBV.
2. **Parseo** — Los PDF son procesados con `pdfplumber`, `camelot-py` y `tabula-py` para extraer tablas y datos financieros.
3. **Limpieza** — `cleaners.py` normaliza, valida y estructura los datos extraídos.
4. **Carga** — Los datos procesados se persisten en PostgreSQL a través de los modelos de Django.

El pipeline se ejecuta mediante el comando de gestión:

```bash
python manage.py run_pipeline
```

## Documentación adicional

- **Swagger UI** — Disponible en `/api/docs/` con el servidor en ejecución.
- **Redoc** — Disponible en `/api/redoc/`.
- **Schema OpenAPI** — Disponible en `/api/schema/`.
- **Documentación del proyecto** — Ver el directorio `docs/` para arquitectura, base de datos, despliegue y más.

---

<div align="center">
  <p>Desarrollado como proyecto de fin de semestre — PGM-II, Universidad Franz Tamayo</p>
</div>
