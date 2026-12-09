"""Notificaciones de la campana de la cabecera, derivadas de datos existentes.

No hay tabla propia: cada notificación sale de ProcesoCarga (pipeline
terminado), de ReporteFinanciero (reportes en revisión) o de la bitácora
(respaldos generados y accesos denegados). Qué ve cada rol:

| Evento                 | Admin | Analista | Inversionista | Auditor |
| Pipeline terminado     | sí    | sí       | solo exitosos | no      |
| Reportes en revisión   | sí    | sí       | no            | sí      |
| Respaldo generado      | sí    | no       | no            | sí      |
| Acceso denegado        | sí    | no       | no            | sí      |

El estado "leída" lo guarda el cliente (fecha de la última vista), así que
el identificador de cada notificación debe ser estable.
"""
from datetime import timedelta

from django.db.models import Max
from django.utils import timezone

from apps.audit.models import BitacoraSistema
from apps.financials.models import ReporteFinanciero
from apps.processing.models import ProcesoCarga
from core.permissions import ADMINISTRADOR, ANALISTA, AUDITOR, INVERSIONISTA

REVISION = "REVISION"

VENTANA_DIAS = 7
LIMITE = 20


def roles_de(usuario):
    return set(usuario.groups.values_list("name", flat=True))


def _periodo(reporte):
    if reporte is None:
        return ""
    return f"{reporte.gestion}-T{reporte.trimestre}"


def _pipeline(desde, solo_exitosos):
    procesos = (
        ProcesoCarga.objects.filter(tipo_proceso="carga_completa", fecha_fin__gte=desde)
        .exclude(estado="en_proceso")
        .select_related("empresa", "reporte")
        .order_by("-fecha_fin")
    )
    if solo_exitosos:
        procesos = procesos.filter(estado="exitoso")
    for proceso in procesos[:LIMITE]:
        exitoso = proceso.estado == "exitoso"
        reporte = proceso.reporte
        empresa = proceso.empresa
        codigo = empresa.codigo_bbv if empresa else "Empresa eliminada"
        if solo_exitosos:
            enlace = f"/company/{empresa.pk}" if empresa else None
            titulo = "Nuevos datos disponibles"
        elif reporte is not None and reporte.estado_procesamiento == REVISION:
            enlace = f"/reportes/{reporte.pk}/revision"
            titulo = "Pipeline terminado con observaciones"
        else:
            enlace = "/pipeline"
            titulo = "Pipeline terminado" if exitoso else "Pipeline con error"
        yield {
            "id": f"pipeline-{proceso.pk}",
            "tipo": "pipeline",
            "nivel": "success" if exitoso else "error",
            "titulo": titulo,
            "mensaje": f"{codigo} {_periodo(reporte)}".strip(),
            "fecha": proceso.fecha_fin,
            "enlace": enlace,
        }


def _revision():
    pendientes = ReporteFinanciero.objects.filter(estado_procesamiento=REVISION)
    resumen = pendientes.aggregate(ultima=Max("updated_at"))
    total = pendientes.count()
    if not total:
        return
    yield {
        # Cambia cuando cambia el conjunto pendiente: vuelve a aparecer como no leída.
        "id": f"revision-{total}-{resumen['ultima'].timestamp():.0f}",
        "tipo": "revision",
        "nivel": "warning",
        "titulo": "Reportes en revisión",
        "mensaje": f"{total} reporte{'s' if total != 1 else ''} esperan una decisión.",
        "fecha": resumen["ultima"],
        "enlace": "/reportes/revision",
    }


def _bitacora(accion, desde, tipo, nivel, titulo, enlace):
    eventos = BitacoraSistema.objects.filter(accion=accion, fecha__gte=desde).order_by("-fecha")[:LIMITE]
    for evento in eventos:
        yield {
            "id": f"bitacora-{evento.pk}",
            "tipo": tipo,
            "nivel": nivel,
            "titulo": titulo,
            "mensaje": evento.descripcion or evento.usuario_nombre or "",
            "fecha": evento.fecha,
            "enlace": enlace,
        }


def notificaciones_para(usuario, ahora=None):
    """Lista de notificaciones del usuario, de la más reciente a la más vieja."""
    roles = roles_de(usuario)
    desde = (ahora or timezone.now()) - timedelta(days=VENTANA_DIAS)
    gestiona_datos = bool(roles & {ADMINISTRADOR, ANALISTA})
    vigila = bool(roles & {ADMINISTRADOR, AUDITOR})

    items = []
    if gestiona_datos:
        items += _pipeline(desde, solo_exitosos=False)
    elif INVERSIONISTA in roles:
        items += _pipeline(desde, solo_exitosos=True)
    if gestiona_datos or AUDITOR in roles:
        items += _revision()
    if vigila:
        enlace_bitacora = "/auditor/logs"
        enlace_respaldos = "/admin/backups" if ADMINISTRADOR in roles else enlace_bitacora
        items += _bitacora(BitacoraSistema.Accion.RESPALDO_GENERADO, desde, "respaldo", "success",
                           "Respaldo generado", enlace_respaldos)
        items += _bitacora(BitacoraSistema.Accion.ACCESO_DENEGADO, desde, "acceso_denegado", "warning",
                           "Acceso denegado", enlace_bitacora)

    items.sort(key=lambda n: n["fecha"], reverse=True)
    return items[:LIMITE]
