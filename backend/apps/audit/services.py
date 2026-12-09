"""
Database backup services.

Shared by the `backup_db` / `restore_db` management commands and by the
admin-only REST endpoints, so both paths produce identical files and identical
`EjecucionTarea` bookkeeping.

Respaldos completos o parciales (por módulos), metadatos en
"metadatos/<respaldo>.meta.json" y restauración con respaldo de seguridad previo. La
bitácora de auditoría nunca se restaura (es inmutable).

Every backup run is recorded against the `TareaProgramada` row named
BACKUP_TASK_NAME, which turns the previously unused scheduling schema into the
real audit trail for this job.
"""
import io
import json
from collections import Counter
import logging
import os
import tempfile
from pathlib import Path

from django.conf import settings
from django.core.management import call_command
from django.utils import timezone

from apps.audit.models import EjecucionTarea, TareaProgramada

logger = logging.getLogger(__name__)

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

# Metadatos de cada respaldo: "<carpeta de respaldos>/metadatos/<respaldo>.meta.json".
# En una subcarpeta para que los listados de *.json solo vean respaldos.
CARPETA_METADATOS = "metadatos"
SUFIJO_METADATOS = ".meta.json"

TIPO_COMPLETO = "completo"
TIPO_PARCIAL = "parcial"
TIPOS_RESPALDO = (TIPO_COMPLETO, TIPO_PARCIAL)

# Módulos de un respaldo parcial -> modelos (app_label.Modelo) que se vuelcan.
MODULOS_RESPALDO = {
    "usuarios_roles": [
        "accounts.Genero",
        "auth.Group",
        "accounts.Usuario",
        "accounts.PerfilUsuario",
        "accounts.Direccion",
    ],
    "empresas_sectores": ["financials.SectorEmpresa", "financials.Empresa"],
    "reportes": ["financials.ReporteFinanciero", "financials.CuentaReporte"],
    "indicadores": [
        "analytics.CatalogoIndicador",
        "analytics.IndicadorFinanciero",
        "analytics.ValorIndicador",
    ],
    "bitacora": ["audit.BitacoraSistema"],
}

# La bitácora es de solo inserción: loaddata (save_base con raw=True) haría
# UPDATE sobre las filas existentes con el mismo id y reescribiría la historia.
# Por eso nunca se restaura; el respaldo de la bitácora sirve como archivo.
MODELOS_NO_RESTAURABLES = {"audit.bitacorasistema"}

PREFIJO_PARCIAL = "backup_parcial_"
PREFIJO_SEGURIDAD = "backup_seguridad_"


class BackupPathError(Exception):
    """Raised when a requested backup path escapes the backups directory."""


class BackupFileError(Exception):
    """Raised when a backup file is missing or is not valid JSON."""


class RespaldoInvalidoError(Exception):
    """Tipo o módulos de respaldo no válidos."""


class ConfirmacionRestauracionError(Exception):
    """La confirmación escrita no coincide con el nombre del respaldo."""


def get_backups_dir():
    """Return the backups directory, creating it when missing."""
    default_dir = Path(settings.BASE_DIR).parent / "scripts" / "backups"
    directory = Path(getattr(settings, "BACKUPS_DIR", default_dir))
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def build_backup_filename(moment=None, prefijo=BACKUP_FILENAME_PREFIX):
    """Return a timestamped backup filename such as `backup_20260907_143000.json`."""
    moment = moment or timezone.localtime()
    stamp = moment.strftime(BACKUP_TIMESTAMP_FORMAT)
    return f"{prefijo}{stamp}{BACKUP_FILENAME_SUFFIX}"


def _destino_libre(directorio, nombre):
    """Agrega _1, _2... si ya existe un respaldo con ese nombre (mismo segundo)."""
    destino = directorio / nombre
    contador = 1
    while destino.exists():
        destino = directorio / f"{Path(nombre).stem}_{contador}{BACKUP_FILENAME_SUFFIX}"
        contador += 1
    return destino


def validar_modulos(tipo, modulos):
    """Normaliza (tipo, modulos). Lanza RespaldoInvalidoError si no son válidos."""
    tipo = (tipo or TIPO_COMPLETO).strip().lower()
    if tipo not in TIPOS_RESPALDO:
        raise RespaldoInvalidoError("El tipo de respaldo debe ser 'completo' o 'parcial'.")
    if tipo == TIPO_COMPLETO:
        return tipo, []
    if not isinstance(modulos, (list, tuple)) or not modulos:
        raise RespaldoInvalidoError("Un respaldo parcial requiere al menos un módulo.")
    desconocidos = [m for m in modulos if m not in MODULOS_RESPALDO]
    if desconocidos:
        raise RespaldoInvalidoError(
            "Módulos no válidos: " + ", ".join(str(m) for m in desconocidos)
            + ". Disponibles: " + ", ".join(MODULOS_RESPALDO) + "."
        )
    # Sin duplicados y en el orden canónico (respeta dependencias entre modelos).
    return tipo, [m for m in MODULOS_RESPALDO if m in modulos]


def modelos_de(modulos):
    return [modelo for modulo in modulos for modelo in MODULOS_RESPALDO[modulo]]


def ruta_metadatos(ruta_respaldo):
    ruta = Path(ruta_respaldo)
    return ruta.parent / CARPETA_METADATOS / (ruta.stem + SUFIJO_METADATOS)


def leer_metadatos(ruta_respaldo):
    ruta = ruta_metadatos(ruta_respaldo)
    if not ruta.is_file():
        return {}
    try:
        with ruta.open("r", encoding="utf-8") as handler:
            datos = json.load(handler)
        return datos if isinstance(datos, dict) else {}
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return {}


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


def create_backup(output=None, tipo=TIPO_COMPLETO, modulos=None, usuario=None, motivo=""):
    """
    Dump the database (completo) or only the models of the chosen modules
    (parcial) to a JSON file and record the run as an EjecucionTarea.

    `output` overrides the destination path; otherwise a timestamped file is
    written inside the backups directory. En metadatos/ se escribe
    "<nombre>.meta.json" (fecha, usuario, tipo, módulos, tablas, tamaño) y se
    registra RESPALDO_GENERADO en la bitácora. Raises whatever `dumpdata`
    raises after flagging the execution as failed.
    """
    from apps.audit.registro import registrar_evento

    tipo, modulos = validar_modulos(tipo, modulos)
    if output:
        destino = Path(output).expanduser().resolve()
        destino.parent.mkdir(parents=True, exist_ok=True)
    else:
        prefijo = PREFIJO_SEGURIDAD if motivo else (PREFIJO_PARCIAL if tipo == TIPO_PARCIAL else BACKUP_FILENAME_PREFIX)
        directorio = get_backups_dir()
        destino = _destino_libre(directorio, build_backup_filename(prefijo=prefijo))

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
        if tipo == TIPO_PARCIAL:
            call_command("dumpdata", *modelos_de(modulos), natural_foreign=True, stdout=buffer, verbosity=0)
        else:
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

    tablas = sorted({registro["model"] for registro in registros})
    metadatos = {
        "nombre": destino.name,
        "fecha": timezone.localtime().isoformat(),
        "usuario": usuario.get_username() if usuario is not None else "sistema",
        "tipo": tipo,
        "modulos": modulos,
        "tablas": tablas,
        "registros": len(registros),
        "conteo_por_tabla": dict(Counter(registro["model"] for registro in registros)),
        "tamano_bytes": tamano,
        "motivo": motivo,
    }
    try:
        ruta_meta = ruta_metadatos(destino)
        ruta_meta.parent.mkdir(parents=True, exist_ok=True)
        with ruta_meta.open("w", encoding="utf-8") as handler:
            json.dump(metadatos, handler, indent=2, ensure_ascii=False)
    except OSError:
        logger.exception("No se pudieron guardar los metadatos del respaldo %s", destino.name)

    ejecucion.estado = ESTADO_EXITOSO
    ejecucion.fecha_fin = timezone.now()
    ejecucion.resultado = f"Respaldo {tipo} generado: {destino.name} ({tamano} bytes)"
    ejecucion.save(update_fields=["estado", "fecha_fin", "resultado"])

    registrar_evento(
        "RESPALDO_GENERADO", "respaldo", destino.name,
        nuevo={"tipo": tipo, "modulos": modulos, "tablas": tablas, "tamano_bytes": tamano, "motivo": motivo},
        descripcion=f"Respaldo {tipo} generado: {destino.name}." + (f" Motivo: {motivo}." if motivo else ""),
        usuario=usuario,
    )

    return {
        "nombre": destino.name,
        "ruta": str(destino),
        "tamano_bytes": tamano,
        "id_ejecucion": ejecucion.id_ejecucion,
        "tipo": tipo,
        "modulos": modulos,
        "tablas": tablas,
    }


def _autores_segun_bitacora(nombres):
    """Usuario que generó cada respaldo según la bitácora (respaldos sin metadatos)."""
    from apps.audit.models import BitacoraSistema

    eventos = (
        BitacoraSistema.objects.filter(accion="RESPALDO_GENERADO", id_registro__in=nombres)
        .order_by("fecha")
        .values_list("id_registro", "usuario_nombre")
    )
    return {nombre: usuario or "sistema" for nombre, usuario in eventos}


def list_backups():
    """Return the available backup files (con sus metadatos), newest first."""
    directory = get_backups_dir()
    archivos = []
    sin_autor = []

    for ruta in directory.glob(f"*{BACKUP_FILENAME_SUFFIX}"):
        if not ruta.is_file() or ruta.name.endswith(SUFIJO_METADATOS):
            continue
        estadisticas = ruta.stat()
        creado = timezone.datetime.fromtimestamp(
            estadisticas.st_mtime, tz=timezone.get_current_timezone()
        ).isoformat()
        meta = leer_metadatos(ruta)
        archivos.append(
            {
                "nombre": ruta.name,
                "tamano_bytes": estadisticas.st_size,
                "created_at": creado,
                "fecha": meta.get("fecha") or creado,
                "usuario": meta.get("usuario", ""),
                # Los respaldos anteriores a los metadatos eran siempre completos.
                "tipo": meta.get("tipo", TIPO_COMPLETO),
                "modulos": meta.get("modulos", []),
                "tablas": meta.get("tablas", []),
                "registros": meta.get("registros"),
                "motivo": meta.get("motivo", ""),
            }
        )
        if not archivos[-1]["usuario"]:
            sin_autor.append(ruta.name)

    if sin_autor:
        autores = _autores_segun_bitacora(sin_autor)
        for archivo in archivos:
            if not archivo["usuario"]:
                archivo["usuario"] = autores.get(archivo["nombre"], "")

    return sorted(archivos, key=lambda item: (item["fecha"], item["nombre"]), reverse=True)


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

    if candidato.suffix.lower() != BACKUP_FILENAME_SUFFIX or candidato.name.endswith(SUFIJO_METADATOS):
        raise BackupPathError("Solo se pueden descargar respaldos en formato JSON.")

    if not candidato.is_file():
        raise BackupFileError("El archivo de respaldo no existe.")

    return candidato


def _modulo_de_modelo():
    """'financials.empresa' -> 'empresas_sectores' (minúsculas, como en dumpdata)."""
    return {
        modelo.lower(): modulo for modulo, modelos in MODULOS_RESPALDO.items() for modelo in modelos
    }


def detalle_respaldo(nombre):
    """Metadatos de un respaldo con el conteo de registros por tabla y módulo.

    Los respaldos anteriores al conteo se leen una vez y el conteo queda
    guardado en sus metadatos.
    """
    ruta = resolve_backup_path(nombre)
    meta = leer_metadatos(ruta)
    conteo = meta.get("conteo_por_tabla")
    if not isinstance(conteo, dict):
        try:
            with ruta.open("r", encoding="utf-8") as handler:
                registros = json.load(handler)
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise BackupFileError(f"El respaldo {ruta.name} no es un JSON válido: {exc}")
        if not isinstance(registros, list):
            registros = []
        conteo = dict(Counter(r.get("model", "desconocido") for r in registros if isinstance(r, dict)))
        meta = {**meta, "conteo_por_tabla": conteo, "registros": sum(conteo.values()),
                "tablas": sorted(conteo)}
        try:
            ruta_meta = ruta_metadatos(ruta)
            ruta_meta.parent.mkdir(parents=True, exist_ok=True)
            with ruta_meta.open("w", encoding="utf-8") as handler:
                json.dump(meta, handler, indent=2, ensure_ascii=False)
        except OSError:
            logger.exception("No se pudo guardar el conteo del respaldo %s", ruta.name)

    modulos = _modulo_de_modelo()
    por_modulo = {}
    for tabla, cantidad in sorted(conteo.items()):
        modulo = modulos.get(tabla, "otros")
        grupo = por_modulo.setdefault(modulo, {"modulo": modulo, "registros": 0, "tablas": []})
        grupo["registros"] += cantidad
        grupo["tablas"].append({"tabla": tabla, "registros": cantidad})

    usuario = meta.get("usuario") or _autores_segun_bitacora([ruta.name]).get(ruta.name, "")
    return {
        "nombre": ruta.name,
        "fecha": meta.get("fecha"),
        "usuario": usuario,
        "tipo": meta.get("tipo", TIPO_COMPLETO),
        "modulos": meta.get("modulos", []),
        "motivo": meta.get("motivo", ""),
        "tamano_bytes": ruta.stat().st_size,
        "registros": sum(conteo.values()),
        "por_modulo": list(por_modulo.values()),
    }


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
    """
    Load a validated backup file into the database.

    Las filas de la bitácora (MODELOS_NO_RESTAURABLES) se descartan antes de
    `loaddata`: la bitácora es inmutable y no se reescribe. Devuelve un dict
    con el archivo, los objetos restaurados y los descartados.
    """
    archivo = validate_backup_file(ruta)
    with archivo.open("r", encoding="utf-8") as handler:
        registros = json.load(handler)
    if not isinstance(registros, list):
        raise BackupFileError(f"El archivo '{archivo}' no tiene el formato de un respaldo.")

    restaurables = [r for r in registros if str(r.get("model", "")).lower() not in MODELOS_NO_RESTAURABLES]
    excluidos = len(registros) - len(restaurables)

    # loaddata necesita una ruta con extensión de fixture.
    descriptor, temporal = tempfile.mkstemp(suffix=BACKUP_FILENAME_SUFFIX)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handler:
            json.dump(restaurables, handler, ensure_ascii=False)
        if restaurables:
            call_command("loaddata", temporal, verbosity=0)
    finally:
        os.unlink(temporal)

    return {"archivo": archivo, "restaurados": len(restaurables), "excluidos_bitacora": excluidos}


def restaurar_respaldo(nombre, confirmacion, usuario=None):
    """
    Restauración desde la interfaz: exige que `confirmacion` sea exactamente el
    nombre del archivo, genera antes un respaldo completo de seguridad y
    registra RESPALDO_RESTAURADO en la bitácora.
    """
    from apps.audit.registro import registrar_evento

    ruta = resolve_backup_path(nombre)
    if (confirmacion or "").strip() != ruta.name:
        raise ConfirmacionRestauracionError(
            "La confirmación no coincide: escriba exactamente el nombre del archivo de respaldo."
        )
    validate_backup_file(ruta)

    seguridad = create_backup(usuario=usuario, motivo=f"seguridad previa a restaurar {ruta.name}")
    resultado = restore_backup(ruta)

    registrar_evento(
        "RESPALDO_RESTAURADO", "respaldo", ruta.name,
        nuevo={
            "respaldo_seguridad": seguridad["nombre"],
            "restaurados": resultado["restaurados"],
            "excluidos_bitacora": resultado["excluidos_bitacora"],
        },
        descripcion=(
            f"Restauración desde {ruta.name}. Respaldo de seguridad previo: {seguridad['nombre']}."
        ),
        usuario=usuario,
    )
    return {
        "nombre": ruta.name,
        "respaldo_seguridad": seguridad["nombre"],
        "restaurados": resultado["restaurados"],
        "excluidos_bitacora": resultado["excluidos_bitacora"],
    }
