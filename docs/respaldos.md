# Respaldos de la base de datos

Los respaldos son archivos JSON generados con `dumpdata` (sin `contenttypes` ni
`auth.permission`, que las migraciones vuelven a crear). Solo el rol
Administrador puede generarlos, listarlos, descargarlos y restaurarlos.

## Generar desde la interfaz: completo o parcial

1. Iniciar sesión como Administrador y abrir **Administración → Respaldos**
   (`/admin/backups`).
2. Elegir el tipo:
   - **Completo**: toda la base (como `backup_db`). Archivo
     `backup_AAAAMMDD_HHMMSS.json`.
   - **Parcial**: solo los módulos marcados. Archivo
     `backup_parcial_AAAAMMDD_HHMMSS.json`.
3. Pulsar **Generar respaldo** (`POST /api/backups/` con
   `{"tipo": "completo" | "parcial", "modulos": [...]}`).

Módulos del respaldo parcial (modelos que se vuelcan con `dumpdata`):

| Módulo              | Modelos                                                                  |
| ------------------- | ------------------------------------------------------------------------ |
| `usuarios_roles`    | `accounts.Genero`, `auth.Group`, `accounts.Usuario`, `accounts.PerfilUsuario`, `accounts.Direccion` |
| `empresas_sectores` | `financials.SectorEmpresa`, `financials.Empresa`                         |
| `reportes`          | `financials.ReporteFinanciero`, `financials.CuentaReporte`               |
| `indicadores`       | `analytics.CatalogoIndicador`, `analytics.IndicadorFinanciero`, `analytics.ValorIndicador` |
| `bitacora`          | `audit.BitacoraSistema` (solo como archivo; ver "Restaurar")            |

Un respaldo parcial no es autosuficiente: por ejemplo, `reportes` sin
`empresas_sectores` solo se puede restaurar sobre una base donde ya existan
esas empresas.

## Historial

`GET /api/backups/` devuelve, del más reciente al más antiguo: nombre, fecha,
usuario, tipo, módulos, tablas (modelos incluidos), tamaño y motivo. Los
metadatos se guardan en `metadatos/<respaldo>.meta.json` dentro de la carpeta
de respaldos (sin tablas nuevas en la base). Los respaldos anteriores a este
cambio no tienen metadatos y se muestran como completos.

## Descargar

En la tabla, **Descargar** (`GET /api/backups/<nombre>/download/`). El archivo
se guarda con su nombre original. Solo se sirven archivos `.json` que estén
directamente en la carpeta de respaldos (sin rutas absolutas ni `..`).

## Restaurar desde la interfaz

1. En la fila del respaldo, **Restaurar**.
2. Primera confirmación: un diálogo advierte que se sobrescribirán los datos.
3. Segunda confirmación: escribir exactamente el nombre del archivo.
4. El backend (`POST /api/backups/<nombre>/restaurar/` con
   `{"confirmacion": "<nombre del archivo>"}`):
   - rechaza la petición (400) si la confirmación no coincide;
   - genera **antes** un respaldo completo de seguridad
     (`backup_seguridad_AAAAMMDD_HHMMSS.json`) y devuelve su nombre;
   - carga el archivo con `loaddata` (la misma lógica que `restore_db`).

**La bitácora de auditoría nunca se restaura.** Es de solo inserción, y
`loaddata` sobrescribiría por clave primaria las filas existentes (reescribiría
la historia). Las filas de `audit.BitacoraSistema` del archivo se descartan y la
respuesta indica cuántas (`excluidos_bitacora`). El módulo `bitacora` sirve para
archivar o entregar una copia de la bitácora, no para volver a cargarla.

## Bitácora

Cada operación queda en la bitácora de auditoría (módulo `respaldos`):
`RESPALDO_GENERADO` (incluye el respaldo de seguridad previo a una
restauración y los generados con `backup_db`), `RESPALDO_DESCARGADO` y
`RESPALDO_RESTAURADO` (con el nombre del respaldo de seguridad).

## Desde la consola

```bash
python manage.py backup_db                      # archivo con fecha en scripts/backups/
python manage.py backup_db --output ruta.json   # destino explícito
python manage.py restore_db <archivo> [--force]
```

- `restore_db` valida que el archivo exista y sea JSON antes de tocar la base.
  Sin `--force` pide escribir `si` para confirmar.
- Usa `loaddata`: inserta o sobrescribe los registros del archivo por clave
  primaria, pero **no borra** los registros que no estén en el respaldo. Para
  volver exactamente al estado del respaldo, restaurar sobre una base vacía y
  migrada (`python manage.py migrate` primero).
- Igual que desde la interfaz, descarta las filas de la bitácora de auditoría.
  A diferencia de la interfaz, no genera un respaldo de seguridad previo:
  conviene correr `backup_db` antes.

## En la nube: el disco es efímero

En el despliegue en la nube el sistema de archivos del contenedor se pierde en
cada reinicio o nuevo despliegue. Los respaldos generados desde la interfaz
quedan en ese disco, así que **hay que descargar cada respaldo** apenas se
genera y guardarlo fuera del servidor. Un respaldo que no se descargó se pierde
con el siguiente reinicio.

## Alternativa: pg_dump / pg_restore

Con la base PostgreSQL administrada conviene complementar lo anterior con un
volcado nativo, que incluye esquema, secuencias e índices:

```bash
# Respaldo (formato personalizado, comprimido)
pg_dump --format=custom --no-owner --dbname "$DATABASE_URL" --file bbv_AAAAMMDD.dump

# Restauración sobre una base vacía
pg_restore --no-owner --clean --if-exists --dbname "$DATABASE_URL" bbv_AAAAMMDD.dump
```

`DATABASE_URL` es la cadena de conexión que entrega el proveedor. La versión de
`pg_dump` debe ser igual o mayor que la del servidor. Muchos proveedores
también ofrecen respaldos automáticos propios; revisar su retención en el panel.
