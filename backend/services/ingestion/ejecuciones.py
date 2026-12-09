"""Ejecuciones del pipeline en segundo plano, con avance por etapa y cancelación.

Flujo:
- `iniciar_ejecucion` valida los periodos, crea la EjecucionPipeline y lanza un
  hilo; la petición HTTP responde al instante.
- El hilo (`ejecutar`) procesa periodo por periodo y guarda el avance de cada
  etapa (descarga → extracción → limpieza → validación) en `periodos`.
- `cancelar_ejecucion` deja la ejecución en CANCELADO de inmediato; el hilo lo
  ve en el siguiente punto de control (antes de cada periodo, entre etapas y
  entre intentos de descarga) y no procesa nada más.

No se encolan periodos aún no publicados: la BBV publica después del cierre
del trimestre, así que antes de la fecha de cierre + PLAZO_PUBLICACION_DIAS
el PDF no existe y solo se acumularían intentos fallidos.
"""
import contextvars
import logging
import threading
import time
from datetime import date, timedelta

from django.db import close_old_connections, transaction
from django.utils import timezone

from apps.audit.models import BitacoraSistema
from apps.audit.registro import registrar_evento
from apps.financials.models import ReporteFinanciero
from apps.processing.models import EjecucionPipeline
from services.ingestion.pipeline import EjecucionCancelada, FinancialPipeline

logger = logging.getLogger(__name__)

PLAZO_PUBLICACION_DIAS = 45
CIERRE_TRIMESTRE = {1: (3, 31), 2: (6, 30), 3: (9, 30), 4: (12, 31)}
# Una ejecución sin avances durante este tiempo se da por abandonada (p. ej.
# el proceso del servidor se reinició a mitad de camino).
LIMITE_SIN_AVANCE = timedelta(minutes=10)

ETAPAS = [
    ("descarga", "Descarga"),
    ("extraccion", "Extracción"),
    ("limpieza", "Limpieza"),
    ("validacion", "Validación"),
]

# Estado de cada periodo dentro de una ejecución.
P_PENDIENTE = "pendiente"
P_EN_CURSO = "en_curso"
P_PROCESADO = "procesado"      # cuadra y sin hallazgos
P_VERIFICAR = "verificar"      # procesado con hallazgos: requiere verificación
P_REVISION = "revision"        # quedó EN REVISIÓN (no cuadra o signos)
P_ERROR = "error"
P_CANCELADO = "cancelado"

# Estado de cada periodo en la grilla de selección.
G_PROCESADO = "procesado"
G_REVISION = "revision"
G_ERROR = "error"
G_DISPONIBLE = "disponible"
G_NO_PUBLICADO = "no_publicado"


class PeriodosInvalidos(ValueError):
    pass


class EjecucionEnCurso(RuntimeError):
    pass


# ──────────────────────────────────────────────────────────────
# Regla de publicación y grilla de periodos
# ──────────────────────────────────────────────────────────────

def fecha_publicacion_estimada(gestion, trimestre):
    mes, dia = CIERRE_TRIMESTRE[trimestre]
    return date(gestion, mes, dia) + timedelta(days=PLAZO_PUBLICACION_DIAS)


def periodo_publicado(gestion, trimestre, hoy=None):
    hoy = hoy or timezone.localdate()
    return fecha_publicacion_estimada(gestion, trimestre) <= hoy


def grilla_periodos(empresa, desde, hasta, hoy=None):
    """Trimestres de `desde` a `hasta` con su estado para la empresa."""
    reportes = {
        (r.gestion, r.trimestre): r
        for r in ReporteFinanciero.objects.filter(
            empresa=empresa, tipo_periodo="TRIMESTRAL", gestion__gte=desde, gestion__lte=hasta
        )
    }
    filas = []
    for gestion in range(desde, hasta + 1):
        for trimestre in (1, 2, 3, 4):
            reporte = reportes.get((gestion, trimestre))
            if not periodo_publicado(gestion, trimestre, hoy):
                estado = G_NO_PUBLICADO
            elif reporte is None:
                estado = G_DISPONIBLE
            elif reporte.estado_procesamiento == "PROCESADO":
                estado = G_PROCESADO
            elif reporte.estado_procesamiento == "REVISION":
                estado = G_REVISION
            elif reporte.estado_procesamiento == "ERROR":
                estado = G_ERROR
            else:
                estado = G_DISPONIBLE
            filas.append({
                "gestion": gestion,
                "trimestre": trimestre,
                "estado": estado,
                "id_reporte": reporte.pk if reporte else None,
                # Solo para los que fallaron: NO_PUBLICADO_BBV, REINTENTABLE o nulo.
                "diagnostico_error": reporte.diagnostico_error if estado == G_ERROR else None,
                "publicacion_estimada": fecha_publicacion_estimada(gestion, trimestre).isoformat(),
            })
    return filas


# ──────────────────────────────────────────────────────────────
# Inicio y cancelación
# ──────────────────────────────────────────────────────────────

def _periodo_vacio(gestion, trimestre):
    return {
        "gestion": gestion,
        "trimestre": trimestre,
        "estado": P_PENDIENTE,
        "etapas": [{"clave": c, "nombre": n, "estado": P_PENDIENTE, "duracion_ms": None, "error": ""}
                   for c, n in ETAPAS],
        "id_reporte": None,
        "mensaje": "",
        "hallazgos": 0,
        "aprobado_por_regla": False,
    }


def _marcar_abandonadas(empresa=None):
    limite = timezone.now() - LIMITE_SIN_AVANCE
    filtro = {"empresa": empresa} if empresa is not None else {}
    EjecucionPipeline.objects.filter(
        estado=EjecucionPipeline.EN_CURSO, fecha_actualizacion__lt=limite, **filtro
    ).update(
        estado=EjecucionPipeline.ERROR, fecha_fin=timezone.now(),
        mensaje_error="Ejecución abandonada: no avanzó durante 10 minutos.",
    )


def iniciar_ejecucion(empresa, periodos, usuario=None, aprobar_automatico=True, hoy=None):
    """Valida los periodos, crea la ejecución y la lanza en un hilo.

    Se omiten los no publicados y los ya procesados; los que fallaron antes
    (ERROR) se reintentan. Devuelve (ejecucion, omitidos).
    """
    vistos, validos, omitidos = set(), [], []
    procesados = set(
        ReporteFinanciero.objects.filter(
            empresa=empresa, tipo_periodo="TRIMESTRAL", estado_procesamiento="PROCESADO"
        ).values_list("gestion", "trimestre")
    )
    for periodo in periodos:
        try:
            gestion, trimestre = int(periodo["gestion"]), int(periodo["trimestre"])
        except (KeyError, TypeError, ValueError):
            raise PeriodosInvalidos("Cada periodo debe tener gestion y trimestre enteros.")
        if trimestre not in CIERRE_TRIMESTRE or not 1990 <= gestion <= 2100:
            raise PeriodosInvalidos(f"Periodo inválido: {gestion}-T{trimestre}.")
        if (gestion, trimestre) in vistos:
            continue
        vistos.add((gestion, trimestre))
        if not periodo_publicado(gestion, trimestre, hoy):
            omitidos.append({"gestion": gestion, "trimestre": trimestre, "motivo": "No publicado aún"})
        elif (gestion, trimestre) in procesados:
            omitidos.append({"gestion": gestion, "trimestre": trimestre, "motivo": "Ya procesado"})
        else:
            validos.append((gestion, trimestre))
    if not validos:
        raise PeriodosInvalidos("No hay periodos para procesar: todos están procesados o aún no se publicaron.")

    _marcar_abandonadas(empresa)
    with transaction.atomic():
        previa = EjecucionPipeline.objects.select_for_update().filter(
            empresa=empresa, estado=EjecucionPipeline.EN_CURSO
        ).first()
        if previa is not None:
            raise EjecucionEnCurso(f"Ya hay una ejecución en curso para {empresa.codigo_bbv} (n.º {previa.pk}).")
        ejecucion = EjecucionPipeline.objects.create(
            empresa=empresa,
            usuario=usuario if getattr(usuario, "is_authenticated", False) else None,
            aprobar_automatico=aprobar_automatico,
            periodos=[_periodo_vacio(g, t) for g, t in sorted(validos)],
        )
    transaction.on_commit(lambda: lanzar_en_hilo(ejecucion.pk))
    return ejecucion, omitidos


def lanzar_en_hilo(id_ejecucion):
    # Los hilos no heredan las ContextVar: se copia el contexto de auditoría
    # (usuario, IP) de la petición que inició la ejecución.
    contexto = contextvars.copy_context()
    threading.Thread(
        target=contexto.run, args=(_ejecutar_en_hilo, id_ejecucion),
        name=f"pipeline-{id_ejecucion}", daemon=True,
    ).start()


def _ejecutar_en_hilo(id_ejecucion):
    try:
        ejecutar(id_ejecucion)
    finally:
        close_old_connections()


def cancelar_ejecucion(ejecucion):
    """Deja la ejecución en CANCELADO al instante. Devuelve si estaba en curso."""
    return EjecucionPipeline.objects.filter(pk=ejecucion.pk, estado=EjecucionPipeline.EN_CURSO).update(
        estado=EjecucionPipeline.CANCELADO, cancelacion_solicitada=True, fecha_fin=timezone.now(),
    ) > 0


def consultar(ejecucion):
    """Estado actual; antes marca como abandonada la que dejó de avanzar."""
    _marcar_abandonadas(ejecucion.empresa)
    ejecucion.refresh_from_db()
    return ejecucion


# ──────────────────────────────────────────────────────────────
# Ejecución (corre en el hilo)
# ──────────────────────────────────────────────────────────────

def _cancelacion_pedida(id_ejecucion):
    return EjecucionPipeline.objects.filter(pk=id_ejecucion, cancelacion_solicitada=True).exists()


class _Observador:
    """Guarda en la base el avance de cada etapa de un periodo."""

    def __init__(self, id_ejecucion, periodos, indice):
        self.id_ejecucion = id_ejecucion
        self.periodos = periodos
        self.periodo = periodos[indice]
        self._inicio = {}

    def guardar(self):
        EjecucionPipeline.objects.filter(pk=self.id_ejecucion).update(
            periodos=self.periodos, fecha_actualizacion=timezone.now()
        )

    def _etapa(self, clave):
        return next(e for e in self.periodo["etapas"] if e["clave"] == clave)

    def iniciar(self, clave):
        self._inicio[clave] = time.monotonic()
        self._etapa(clave)["estado"] = P_EN_CURSO
        self.guardar()

    def terminar(self, clave, error=None):
        etapa = self._etapa(clave)
        inicio = self._inicio.get(clave)
        etapa["duracion_ms"] = round((time.monotonic() - inicio) * 1000) if inicio else None
        etapa["estado"] = P_ERROR if error else P_PROCESADO
        etapa["error"] = str(error or "")
        self.guardar()

    def cancelado(self):
        return _cancelacion_pedida(self.id_ejecucion)


def _limpiar_reporte_cancelado(pipeline):
    """Si el reporte se creó en este periodo y quedó sin datos, se borra: una
    cancelación no debe dejar filas nuevas en los conteos de reportes."""
    actual = getattr(pipeline, "reporte_actual", None)
    reporte = ReporteFinanciero.objects.filter(pk=actual.pk).first() if actual is not None else None
    if getattr(pipeline, "reporte_creado", False) and reporte and reporte.estado_procesamiento in ("PENDIENTE", "DESCARGADO"):
        reporte.delete()


def _aprobar_por_regla(reporte, ejecucion):
    registrar_evento(
        BitacoraSistema.Accion.REVISION, ReporteFinanciero._meta.db_table, reporte.pk,
        nuevo={"resultado": "APROBADO_POR_REGLA", "estado_procesamiento": reporte.estado_procesamiento},
        descripcion=(
            f"Aprobado por regla: {reporte.empresa.codigo_bbv} {reporte.gestion}-T{reporte.trimestre} "
            "cuadra y no tiene hallazgos (ejecución del pipeline n.º "
            f"{ejecucion.pk})."
        ),
        usuario=ejecucion.usuario,
    )


def ejecutar(id_ejecucion, crear_pipeline=None):
    """Procesa los periodos de la ejecución. Síncrono: el hilo lo llama."""
    from services.ingestion.revision_humana import (
        ecuacion_contable, hallazgos_de_reporte, pasar_a_verificacion, totales_de,
    )

    ejecucion = EjecucionPipeline.objects.select_related("empresa", "usuario").get(pk=id_ejecucion)
    periodos = ejecucion.periodos
    pipeline = (crear_pipeline or FinancialPipeline)(usuario=ejecucion.usuario)

    try:
        for indice, periodo in enumerate(periodos):
            if _cancelacion_pedida(id_ejecucion):
                break
            observador = _Observador(id_ejecucion, periodos, indice)
            periodo["estado"] = P_EN_CURSO
            observador.guardar()
            try:
                resultado = pipeline.procesar_reporte(
                    ejecucion.empresa, periodo["gestion"], periodo["trimestre"], observador=observador
                )
            except EjecucionCancelada:
                _limpiar_reporte_cancelado(pipeline)
                periodo["estado"] = P_CANCELADO
                periodo["mensaje"] = "Cancelado por el usuario."
                for etapa in periodo["etapas"]:
                    if etapa["estado"] in (P_PENDIENTE, P_EN_CURSO):
                        etapa["estado"] = P_CANCELADO
                observador.guardar()
                break

            reporte = ReporteFinanciero.objects.filter(
                empresa=ejecucion.empresa, gestion=periodo["gestion"], trimestre=periodo["trimestre"],
                tipo_periodo="TRIMESTRAL",
            ).select_related("empresa").first()
            periodo["id_reporte"] = reporte.pk if reporte else None
            if resultado.get("success") and reporte is not None:
                hallazgos = hallazgos_de_reporte(reporte)
                periodo["hallazgos"] = len(hallazgos)
                cuadra = ecuacion_contable(totales_de(reporte))["cuadra"]
                if hallazgos or not cuadra:
                    # Requiere verificación: queda EN REVISIÓN (y en la cola) hasta que se apruebe.
                    periodo["estado"] = P_VERIFICAR
                    periodo["mensaje"] = f"{len(hallazgos)} hallazgo(s) para verificar."
                    pasar_a_verificacion(reporte, f"Requiere verificación: {len(hallazgos)} hallazgo(s) contable(s).")
                elif ejecucion.aprobar_automatico:
                    periodo["estado"] = P_PROCESADO
                    _aprobar_por_regla(reporte, ejecucion)
                    periodo["aprobado_por_regla"] = True
                else:
                    # Sin aprobación automática, hasta los que cuadran se verifican a mano.
                    periodo["estado"] = P_VERIFICAR
                    periodo["mensaje"] = "Cuadra y sin hallazgos: pendiente de aprobación manual."
                    pasar_a_verificacion(reporte, "Pendiente de aprobación manual (aprobación automática desactivada).")
            elif resultado.get("en_revision"):
                periodo["estado"] = P_REVISION
                periodo["mensaje"] = str(resultado.get("error") or "")
            else:
                periodo["estado"] = P_ERROR
                periodo["mensaje"] = str(resultado.get("error") or "Error desconocido.")
            observador.guardar()

        # Lo que no llegó a procesarse por la cancelación queda marcado.
        if _cancelacion_pedida(id_ejecucion):
            for periodo in periodos:
                if periodo["estado"] in (P_PENDIENTE, P_EN_CURSO):
                    periodo["estado"] = P_CANCELADO
            EjecucionPipeline.objects.filter(pk=id_ejecucion).update(periodos=periodos)
        EjecucionPipeline.objects.filter(pk=id_ejecucion, estado=EjecucionPipeline.EN_CURSO).update(
            estado=EjecucionPipeline.COMPLETADO, fecha_fin=timezone.now(), periodos=periodos,
        )
    except Exception as error:  # el hilo no debe morir en silencio
        logger.exception("Falló la ejecución %s del pipeline", id_ejecucion)
        EjecucionPipeline.objects.filter(pk=id_ejecucion, estado=EjecucionPipeline.EN_CURSO).update(
            estado=EjecucionPipeline.ERROR, fecha_fin=timezone.now(), mensaje_error=str(error)[:500],
        )


def serializar(ejecucion):
    periodos = ejecucion.periodos or []
    terminados = [p for p in periodos if p["estado"] not in (P_PENDIENTE, P_EN_CURSO)]
    return {
        "id_ejecucion": ejecucion.pk,
        "empresa": ejecucion.empresa_id,
        "empresa_codigo": ejecucion.empresa.codigo_bbv,
        "empresa_nombre": ejecucion.empresa.nombre,
        "usuario": getattr(ejecucion.usuario, "username", None),
        "estado": ejecucion.estado,
        "aprobar_automatico": ejecucion.aprobar_automatico,
        "periodos": periodos,
        "total": len(periodos),
        "terminados": len(terminados),
        "mensaje_error": ejecucion.mensaje_error,
        "fecha_inicio": ejecucion.fecha_inicio,
        "fecha_fin": ejecucion.fecha_fin,
    }
