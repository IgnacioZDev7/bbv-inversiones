"""Resumen de la página Pipeline: KPIs, series por gestión, errores por etapa
e historial de ejecuciones.

Una "ejecución" es un ProcesoCarga de tipo carga_completa (una empresa y un
periodo). Sus etapas (descarga, extracción, limpieza, cálculo) son los demás
ProcesoCarga del mismo reporte; la etapa que falló es la causa del error.
"""
from django.db.models import Count, Q

from apps.financials.models import ReporteFinanciero
from apps.processing.models import ProcesoCarga

ETAPAS = dict(ProcesoCarga.TIPOS)
LIMITE_HISTORIAL = 50
NO_PUBLICADO_BBV = ReporteFinanciero.DiagnosticoError.NO_PUBLICADO_BBV

# Reporte en ERROR porque la BBV nunca publicó el PDF (diagnóstico por HEAD):
# no es una falla del pipeline y se cuenta aparte.
Q_NO_PUBLICADO_BBV = Q(estado_procesamiento="ERROR", diagnostico_error=NO_PUBLICADO_BBV)
Q_REPORTE_NO_PUBLICADO_BBV = Q(reporte__estado_procesamiento="ERROR", reporte__diagnostico_error=NO_PUBLICADO_BBV)


def _ejecuciones():
    return ProcesoCarga.objects.filter(tipo_proceso="carga_completa")


def _kpis():
    reportes = ReporteFinanciero.objects.aggregate(
        procesados=Count("pk", filter=Q(estado_procesamiento="PROCESADO")),
        en_error=Count("pk", filter=Q(estado_procesamiento="ERROR") & ~Q_NO_PUBLICADO_BBV),
        no_publicado_bbv=Count("pk", filter=Q_NO_PUBLICADO_BBV),
        en_revision=Count("pk", filter=Q(estado_procesamiento="REVISION")),
    )
    terminadas = _ejecuciones().exclude(estado="en_proceso").exclude(
        Q(estado="fallido") & Q_REPORTE_NO_PUBLICADO_BBV
    ).aggregate(
        total=Count("pk"), exitosas=Count("pk", filter=Q(estado="exitoso")),
    )
    ultima = (
        _ejecuciones().exclude(fecha_fin=None).select_related("empresa", "reporte").order_by("-fecha_fin").first()
    )
    tasa = round(100 * terminadas["exitosas"] / terminadas["total"], 1) if terminadas["total"] else None
    return {
        **reportes,
        "tasa_exito": tasa,
        "ejecuciones_totales": terminadas["total"],
        "ultima_ejecucion": _fila_historial(ultima) if ultima else None,
    }


def _por_gestion(hoy=None):
    """Resultado de las ejecuciones por gestión. Las fallidas sobre periodos que
    la BBV todavía no publicaba, o que el diagnóstico por HEAD marcó como no
    publicados por la BBV, se cuentan aparte (no_publicado): no son fallos del
    pipeline. Solo cambia la agrupación de la gráfica, no la base."""
    from services.ingestion.ejecuciones import periodo_publicado

    filas = (
        _ejecuciones()
        .exclude(estado="en_proceso")
        .exclude(reporte=None)
        .values("reporte__gestion", "reporte__trimestre")
        .annotate(
            exitosas=Count("pk", filter=Q(estado="exitoso") & ~Q(reporte__estado_procesamiento="REVISION")),
            en_revision=Count("pk", filter=Q(estado="exitoso") & Q(reporte__estado_procesamiento="REVISION")),
            fallidas=Count("pk", filter=Q(estado="fallido") & ~Q_REPORTE_NO_PUBLICADO_BBV),
            no_publicado_bbv=Count("pk", filter=Q(estado="fallido") & Q_REPORTE_NO_PUBLICADO_BBV),
        )
    )
    por_gestion = {}
    for f in filas:
        gestion, trimestre = f["reporte__gestion"], f["reporte__trimestre"]
        fila = por_gestion.setdefault(
            gestion, {"gestion": gestion, "exitosas": 0, "en_revision": 0, "fallidas": 0, "no_publicado": 0}
        )
        fila["exitosas"] += f["exitosas"]
        fila["en_revision"] += f["en_revision"]
        publicado = trimestre is None or periodo_publicado(gestion, trimestre, hoy)
        fila["fallidas" if publicado else "no_publicado"] += f["fallidas"]
        fila["no_publicado"] += f["no_publicado_bbv"]
    return [por_gestion[g] for g in sorted(por_gestion)]


def _errores_por_etapa():
    filas = (
        ProcesoCarga.objects.filter(estado="fallido")
        .exclude(tipo_proceso="carga_completa")
        .exclude(Q_REPORTE_NO_PUBLICADO_BBV)
        .values("tipo_proceso")
        .annotate(cantidad=Count("pk"))
        .order_by("-cantidad")
    )
    return [{"etapa": ETAPAS.get(f["tipo_proceso"], f["tipo_proceso"]), "cantidad": f["cantidad"]} for f in filas]


def _nombre_usuario(usuario):
    if usuario is None:
        return "Proceso programado"
    nombre = " ".join(p for p in (usuario.nombre, usuario.apellido_paterno) if p)
    return nombre or usuario.username


def _fila_historial(proceso):
    reporte = proceso.reporte
    empresa = proceso.empresa
    usuario = proceso.usuario
    duracion = None
    if proceso.fecha_fin and proceso.fecha_inicio:
        duracion = round((proceso.fecha_fin - proceso.fecha_inicio).total_seconds(), 1)
    return {
        "id": proceso.pk,
        "fecha": proceso.fecha_inicio,
        "fecha_fin": proceso.fecha_fin,
        "duracion_segundos": duracion,
        "usuario": _nombre_usuario(usuario),
        "empresa": empresa.codigo_bbv if empresa else None,
        "empresa_nombre": empresa.nombre if empresa else None,
        "id_empresa": empresa.pk if empresa else None,
        "periodo": f"{reporte.gestion}-T{reporte.trimestre}" if reporte else None,
        "id_reporte": reporte.pk if reporte else None,
        "resultado": proceso.estado,
        "estado_reporte": reporte.estado_procesamiento if reporte else None,
        "diagnostico_error": reporte.diagnostico_error if reporte else None,
        "mensaje_error": proceso.mensaje_error,
    }


def resumen_pipeline():
    historial = (
        _ejecuciones().select_related("empresa", "reporte", "usuario").order_by("-fecha_inicio")[:LIMITE_HISTORIAL]
    )
    return {
        "kpis": _kpis(),
        "por_gestion": _por_gestion(),
        "errores_por_etapa": _errores_por_etapa(),
        "historial": [_fila_historial(p) for p in historial],
    }
