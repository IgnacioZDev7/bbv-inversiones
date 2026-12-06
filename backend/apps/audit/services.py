"""
Database backup services.

Shared by the `backup_db` / `restore_db` management commands and by the
admin-only REST endpoints, so both paths produce identical files and identical
`EjecucionTarea` bookkeeping.

Every backup run is recorded against the `TareaProgramada` row named
BACKUP_TASK_NAME, which turns the previously unused scheduling schema into the
real audit trail for this job.
"""
import io
import json
import os
from pathlib import Path

from django.conf import settings
from django.core.management import call_command
from django.utils import timezone

from apps.audit.models import EjecucionTarea, TareaProgramada

# Scheduled task identity used to group every backup execution.
BACKUP_TASK_NAME = "Respaldo de base de datos"
BACKUP_TASK_CRON = "0 3 * * *"
BACKUP_TASK_DESCRIPTION = (
    "Genera un volcado JSON completo de la base de datos en scripts/backups/."
)

# Execution states persisted in EjecucionTarea.estado.
ESTADO_EN_PROCESO = "EN_PROCESO"
ESTADO_EXITOSO = "EXITOSO"
ESTADO_ERROR = "ERROR"

# Excluded from dumpdata: content types and permissions are recreated by
# migrations, and dumping them makes `loaddata` fail with duplicate-key errors.
EXCLUDED_MODELS = ("contenttypes", "auth.permission")

BACKUP_FILENAME_PREFIX = "backup_"
BACKUP_FILENAME_SUFFIX = ".json"
BACKUP_TIMESTAMP_FORMAT = "%Y%m%d_%H%M%S"


class BackupPathError(Exception):
    """Raised when a requested backup path escapes the backups directory."""


class BackupFileError(Exception):
    """Raised when a backup file is missing or is not valid JSON."""


def get_backups_dir():
    """Return the backups directory, creating it when missing."""
    default_dir = Path(settings.BASE_DIR).parent / "scripts" / "backups"
    directory = Path(getattr(settings, "BACKUPS_DIR", default_dir))
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def build_backup_filename(moment=None):
    """Return a timestamped backup filename such as `backup_20260907_143000.json`."""
    moment = moment or timezone.localtime()
    stamp = moment.strftime(BACKUP_TIMESTAMP_FORMAT)
    return f"{BACKUP_FILENAME_PREFIX}{stamp}{BACKUP_FILENAME_SUFFIX}"


def get_backup_task():
    """Return (creating it once) the TareaProgramada row for the backup job."""
    tarea, _ = TareaProgramada.objects.get_or_create(
        nombre=BACKUP_TASK_NAME,
        defaults={
            "descripcion": BACKUP_TASK_DESCRIPTION,
            "cron": BACKUP_TASK_CRON,
            "activa": True,
        },
    )
    return tarea


def create_backup(output=None):
    """
    Dump the whole database to a JSON file and record the run as an EjecucionTarea.

    `output` overrides the destination path; otherwise a timestamped file is
    written inside the backups directory. Raises whatever `dumpdata` raises
    after flagging the execution as failed.
    """
    if output:
        destino = Path(output).expanduser().resolve()
        destino.parent.mkdir(parents=True, exist_ok=True)
    else:
        destino = get_backups_dir() / build_backup_filename()

    ejecucion = EjecucionTarea.objects.create(
        tarea=get_backup_task(),
        fecha_inicio=timezone.now(),
        estado=ESTADO_EN_PROCESO,
    )

    try:
        # `dumpdata --output` opens the file with the locale codec (cp1252 on
        # Windows), which crashes on the non-latin characters present in the
        # extracted financial data. Capture the dump instead and write it
        # ourselves as explicit UTF-8.
        buffer = io.StringIO()
        call_command(
            "dumpdata",
            exclude=list(EXCLUDED_MODELS),
            natural_foreign=True,
            stdout=buffer,
            verbosity=0,
        )

        # Parsing here also validates the dump before it is stored.
        registros = json.loads(buffer.getvalue())

        with destino.open("w", encoding="utf-8") as handler:
            json.dump(registros, handler, indent=2, ensure_ascii=False)

        tamano = destino.stat().st_size
    except Exception as exc:
        # Never leave a partial/corrupt file behind posing as a valid backup.
        if destino.exists():
            destino.unlink()

        ejecucion.estado = ESTADO_ERROR
        ejecucion.fecha_fin = timezone.now()
        ejecucion.resultado = f"Fallo al generar el respaldo: {exc}"
        ejecucion.save(update_fields=["estado", "fecha_fin", "resultado"])
        raise

    ejecucion.estado = ESTADO_EXITOSO
    ejecucion.fecha_fin = timezone.now()
    ejecucion.resultado = f"Respaldo generado: {destino.name} ({tamano} bytes)"
    ejecucion.save(update_fields=["estado", "fecha_fin", "resultado"])

    return {
        "nombre": destino.name,
        "ruta": str(destino),
        "tamano_bytes": tamano,
        "id_ejecucion": ejecucion.id_ejecucion,
    }


def list_backups():
    """Return the available backup files, newest first."""
    directory = get_backups_dir()
    archivos = []

    for ruta in directory.glob(f"*{BACKUP_FILENAME_SUFFIX}"):
        if not ruta.is_file():
            continue
        estadisticas = ruta.stat()
        archivos.append(
            {
                "nombre": ruta.name,
                "tamano_bytes": estadisticas.st_size,
                "created_at": timezone.datetime.fromtimestamp(
                    estadisticas.st_mtime, tz=timezone.get_current_timezone()
                ).isoformat(),
            }
        )

    return sorted(archivos, key=lambda item: item["nombre"], reverse=True)


def resolve_backup_path(nombre):
    """
    Resolve `nombre` to a real file directly inside the backups directory.

    Rejects absolute paths, nested paths and any `..` traversal so the download
    endpoint can never serve a file from outside the backups directory.
    """
    if not nombre:
        raise BackupPathError("Debe indicar el nombre del archivo de respaldo.")

    base = get_backups_dir().resolve()
    candidato = Path(os.path.normpath(str(base / nombre))).resolve()

    if candidato.parent != base:
        raise BackupPathError("Ruta de respaldo no permitida.")

    if candidato.suffix.lower() != BACKUP_FILENAME_SUFFIX:
        raise BackupPathError("Solo se pueden descargar respaldos en formato JSON.")

    if not candidato.is_file():
        raise BackupFileError("El archivo de respaldo no existe.")

    return candidato


def validate_backup_file(ruta):
    """Validate that `ruta` exists and holds parseable JSON before any DB write."""
    archivo = Path(ruta).expanduser()

    if not archivo.is_file():
        raise BackupFileError(f"El archivo '{archivo}' no existe.")

    try:
        with archivo.open("r", encoding="utf-8") as handler:
            json.load(handler)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise BackupFileError(f"El archivo '{archivo}' no es un JSON valido: {exc}")

    return archivo.resolve()


def restore_backup(ruta):
    """Load a validated backup file into the database."""
    archivo = validate_backup_file(ruta)
    call_command("loaddata", str(archivo), verbosity=0)
    return archivo
