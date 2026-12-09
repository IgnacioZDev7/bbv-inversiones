# Respaldos de la base de datos

Los respaldos son archivos JSON generados con `dumpdata` (sin `contenttypes` ni
`auth.permission`, que las migraciones vuelven a crear). Solo el rol
Administrador puede generarlos, listarlos y descargarlos.

## Generar y descargar desde la interfaz

1. Iniciar sesión como Administrador y abrir **Administración → Respaldos**
   (`/admin/backups`).
2. Pulsar **Generar respaldo**. El backend (`POST /api/backups/`) escribe
   `backup_AAAAMMDD_HHMMSS.json` en `scripts/backups/` (o en `BACKUPS_DIR`) y
   registra la ejecución en la bitácora de tareas.
3. En la tabla, pulsar **Descargar** en la fila del respaldo
   (`GET /api/backups/<nombre>/download/`). El archivo se guarda con su nombre
   original.

Desde la consola se obtiene lo mismo con:

```bash
python manage.py backup_db                      # archivo con fecha en scripts/backups/
python manage.py backup_db --output ruta.json   # destino explícito
```

## Restaurar

```bash
python manage.py restore_db <archivo> [--force]
```

- `<archivo>`: ruta del JSON. Se valida que exista y que sea JSON válido antes
  de tocar la base.
- Sin `--force`, el comando pide escribir `si` para confirmar; con `--force`
  restaura sin preguntar (útil en scripts).
- Usa `loaddata`: inserta o sobrescribe los registros del archivo por clave
  primaria, pero **no borra** los registros que no estén en el respaldo. Para
  volver exactamente al estado del respaldo, restaurar sobre una base vacía y
  migrada (`python manage.py migrate` primero).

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
