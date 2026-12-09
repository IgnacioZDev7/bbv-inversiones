"""Revisión humana de reportes: la etapa "validar, corregir o descartar".

Un reporte llega a revisión si quedó EN REVISIÓN al procesarse (pasivo total
negativo o ecuación contable descuadrada) o si, estando PROCESADO, la
validación contable le encuentra hallazgos (activo negativo, variación mayor a
±50 %, total faltante, hueco en la serie, etc.).

Acciones (todas quedan en la bitácora con el valor anterior y el nuevo):

- aceptar: confirma los valores tal como están. Si el reporte estaba EN
  REVISIÓN, solo se acepta cuando la ecuación contable cuadra.
- corregir: edita totales y/o cuentas; se valida la ecuación antes de aceptar.
- aplicar_sugerencia: aplica el cambio de signo sugerido por el sistema a los
  totales y a las cuentas del grupo correspondiente (2 pasivo, 3 patrimonio).
- rechazar: el reporte queda en ERROR con el motivo y no se usa (sin
  indicadores, fuera del entrenamiento).
"""
from collections import defaultdict
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.utils import timezone

from apps.audit.registro import registrar_evento
from apps.analytics.models import IndicadorFinanciero
from apps.financials.models import CuentaReporte, ReporteFinanciero
from services.analytics.indicator_engine import IndicatorEngine
from services.analytics.persistencia_indicadores import guardar_indicadores
from services.ingestion.cleaners import (
    CAMPOS_PASIVO,
    CAMPOS_PATRIMONIO,
    CAMPOS_TOTALES,
    PREFIJO_CUENTAS_ACTIVO,
    TOLERANCIA_CONTABLE,
    descuadre_contable,
)
from services.ingestion.validacion_contable import ReporteValidable, validar_serie

PROCESADO = "PROCESADO"
REVISION = "REVISION"
ERROR = "ERROR"

ACCION_BITACORA = "REVISION"
TABLA = "reporte_financiero"

PREFIJO_CUENTAS_PASIVO = "2"
PREFIJO_CUENTAS_PATRIMONIO = "3"

# Valor absoluto máximo aceptado al editar (la unidad es miles de Bs).
VALOR_MAXIMO = Decimal("1e15")


class ErrorRevision(Exception):
    """Acción de revisión inválida; el mensaje se muestra al usuario."""


# ──────────────────────────────────────────────────────────────
# Consulta
# ──────────────────────────────────────────────────────────────

def _decimal(valor):
    if valor is None or valor == "":
        return None
    try:
        numero = Decimal(str(valor))
    except (InvalidOperation, ValueError, TypeError):
        raise ErrorRevision(f"Valor no numérico: {valor!r}.")
    if not numero.is_finite() or abs(numero) > VALOR_MAXIMO:
        raise ErrorRevision(f"Valor fuera de rango: {valor!r}.")
    return numero


def totales_de(reporte):
    datos = reporte.datos_extraidos_json or {}
    return {campo: datos.get(campo) for campo in CAMPOS_TOTALES}


def ecuacion_contable(totales):
    activo, pasivo, patrimonio = (totales.get(c) for c in ("total_activo", "total_pasivo", "total_patrimonio"))
    if None in (activo, pasivo, patrimonio):
        return {"activo": activo, "pasivo": pasivo, "patrimonio": patrimonio,
                "diferencia": None, "cuadra": False, "tolerancia": TOLERANCIA_CONTABLE}
    diferencia = descuadre_contable(Decimal(str(activo)), Decimal(str(pasivo)), Decimal(str(patrimonio)))
    return {
        "activo": activo,
        "pasivo": pasivo,
        "patrimonio": patrimonio,
        "diferencia": float(round(diferencia, 2)),
        "cuadra": abs(diferencia) <= TOLERANCIA_CONTABLE,
        "tolerancia": TOLERANCIA_CONTABLE,
    }


def _validable(reporte, cuentas):
    return ReporteValidable(
        empresa=reporte.empresa.codigo_bbv,
        gestion=reporte.gestion,
        trimestre=reporte.trimestre,
        totales=reporte.datos_extraidos_json or {},
        cuentas=cuentas,
    )


def _hallazgo_a_dict(hallazgo):
    valor = hallazgo.valor_observado
    return {
        "tipo": hallazgo.tipo,
        "severidad": hallazgo.severidad,
        "valor": float(valor) if isinstance(valor, Decimal) else valor,
        "detalle": hallazgo.detalle,
    }


def hallazgos_de_reporte(reporte):
    """Hallazgos de la validación contable para este reporte.

    Se compara con el reporte anterior más cercano de la misma empresa, así
    salen también la variación atípica y el hueco en la serie.
    """
    anterior = (
        ReporteFinanciero.objects.filter(
            empresa=reporte.empresa,
            tipo_periodo=reporte.tipo_periodo,
            estado_procesamiento__in=(PROCESADO, REVISION),
        )
        .exclude(pk=reporte.pk)
        .filter(gestion__lte=reporte.gestion)
        .exclude(gestion=reporte.gestion, trimestre__gte=reporte.trimestre or 0)
        .order_by("-gestion", "-trimestre")
        .select_related("empresa")
        .first()
    )
    cuentas = [(c.codigo, c.nombre, c.valor) for c in reporte.cuentas.all()]
    serie = [_validable(reporte, cuentas)]
    if anterior is not None:
        serie.insert(0, _validable(anterior, []))
    return [
        _hallazgo_a_dict(h)
        for h in validar_serie(serie)
        if (h.gestion, h.trimestre) == (reporte.gestion, reporte.trimestre)
    ]


def detalle_revision(reporte):
    """Todo lo que necesita la pantalla de revisión de un reporte."""
    datos = reporte.datos_extraidos_json or {}
    totales = totales_de(reporte)
    return {
        "id_reporte": reporte.id_reporte,
        "empresa": {
            "id_empresa": reporte.empresa_id,
            "nombre": reporte.empresa.nombre,
            "codigo_bbv": reporte.empresa.codigo_bbv,
        },
        "gestion": reporte.gestion,
        "trimestre": reporte.trimestre,
        "estado_procesamiento": reporte.estado_procesamiento,
        "mensaje_error": reporte.mensaje_error,
        "unidad": reporte.unidad,
        "url_pdf": reporte.url_pdf,
        "tiene_pdf": bool(reporte.ruta_archivo),
        "totales": totales,
        "ecuacion": ecuacion_contable(totales),
        "cuentas": [
            {"id_cuenta": c.id_cuenta, "codigo": c.codigo, "nombre": c.nombre, "valor": float(c.valor)}
            for c in reporte.cuentas.order_by("codigo")
        ],
        "observaciones": list(datos.get("observaciones") or []),
        "sugerencias": list(datos.get("sugerencias") or []),
        "hallazgos": hallazgos_de_reporte(reporte),
        "revision": {
            "resultado": reporte.revision_resultado,
            "revisado_por": reporte.revisado_por.get_username() if reporte.revisado_por_id else None,
            "revisado_en": reporte.revisado_en.isoformat() if reporte.revisado_en else None,
            "comentario": reporte.comentario_revision,
        },
    }


def hallazgos_de_la_base(empresa=None):
    """Valida en memoria todos los reportes PROCESADOS y EN REVISIÓN (unas
    2.000 filas), o solo los de ``empresa``. Devuelve los reportes y sus
    hallazgos por (empresa, gestión, trimestre)."""
    filtro = {"empresa": empresa} if empresa is not None else {}
    reportes = list(
        ReporteFinanciero.objects.filter(estado_procesamiento__in=(PROCESADO, REVISION), **filtro)
        .select_related("empresa")
        .order_by("empresa__codigo_bbv", "gestion", "trimestre")
    )
    activos_negativos = defaultdict(list)
    for cuenta in CuentaReporte.objects.filter(
        reporte__in=[r.pk for r in reportes], codigo__startswith=PREFIJO_CUENTAS_ACTIVO, valor__lt=0,
    ).values_list("reporte_id", "codigo", "nombre", "valor"):
        activos_negativos[cuenta[0]].append(cuenta[1:])

    por_periodo = defaultdict(list)
    for hallazgo in validar_serie([_validable(r, activos_negativos.get(r.pk, [])) for r in reportes]):
        por_periodo[(hallazgo.empresa, hallazgo.gestion, hallazgo.trimestre)].append(hallazgo)
    return reportes, por_periodo


def hallazgos_de_empresa(empresa):
    """Hallazgos de la validación contable de toda la serie de una empresa,
    cada uno con el reporte y el periodo al que pertenece."""
    reportes, por_periodo = hallazgos_de_la_base(empresa)
    id_por_periodo = {(r.gestion, r.trimestre): r.pk for r in reportes}
    return [
        {
            "id_reporte": id_por_periodo.get((gestion, trimestre)),
            "gestion": gestion,
            "trimestre": trimestre,
            **_hallazgo_a_dict(hallazgo),
        }
        for (_, gestion, trimestre), hallazgos in sorted(por_periodo.items(), key=lambda k: (k[0][1], k[0][2] or 0))
        for hallazgo in hallazgos
    ]


def cola_de_revision():
    """Reportes pendientes de revisión humana, con la cantidad de hallazgos.

    Incluye los EN REVISIÓN y los PROCESADOS con hallazgos que aún no fueron
    revisados.
    """
    reportes, por_periodo = hallazgos_de_la_base()
    cola = []
    for reporte in reportes:
        hallazgos = por_periodo.get((reporte.empresa.codigo_bbv, reporte.gestion, reporte.trimestre), [])
        en_revision = reporte.estado_procesamiento == REVISION
        if not en_revision and (not hallazgos or reporte.revision_resultado):
            continue
        cola.append({
            "id_reporte": reporte.id_reporte,
            "empresa_nombre": reporte.empresa.nombre,
            "codigo_bbv": reporte.empresa.codigo_bbv,
            "gestion": reporte.gestion,
            "trimestre": reporte.trimestre,
            "estado_procesamiento": reporte.estado_procesamiento,
            "cantidad_hallazgos": len(hallazgos),
            "tipos_hallazgo": sorted({h.tipo for h in hallazgos}),
            "motivo": reporte.mensaje_error or (hallazgos[0].detalle if hallazgos else ""),
        })
    # Primero los EN REVISIÓN (bloquean el uso del reporte), luego por cantidad de hallazgos.
    cola.sort(key=lambda r: (r["estado_procesamiento"] != REVISION, -r["cantidad_hallazgos"]))
    return cola


# ──────────────────────────────────────────────────────────────
# Acciones
# ──────────────────────────────────────────────────────────────

def _instantanea(reporte):
    return {
        "estado_procesamiento": reporte.estado_procesamiento,
        "totales": totales_de(reporte),
        "revision_resultado": reporte.revision_resultado,
    }


def _exigir_balance_valido(totales):
    activo = totales.get("total_activo")
    if activo is None or Decimal(str(activo)) <= 0:
        raise ErrorRevision("El total del activo debe ser mayor que cero.")
    pasivo = totales.get("total_pasivo")
    if pasivo is not None and Decimal(str(pasivo)) < 0:
        raise ErrorRevision("El total del pasivo no puede ser negativo.")
    ecuacion = ecuacion_contable(totales)
    if ecuacion["diferencia"] is not None and not ecuacion["cuadra"]:
        raise ErrorRevision(
            "La ecuación contable no cuadra (Activo − (Pasivo + Patrimonio) = "
            f"{ecuacion['diferencia']}). Corrige los valores, aplica la sugerencia o rechaza el reporte."
        )


def _registrar(reporte, peticion, usuario, anterior, descripcion, extra=None):
    registrar_evento(
        ACCION_BITACORA, TABLA, reporte.pk,
        anterior=anterior,
        nuevo={**_instantanea(reporte), **(extra or {})},
        descripcion=descripcion,
        usuario=usuario,
        peticion=peticion,
        modulo="reportes",
    )


def _aceptar_con(reporte, totales, usuario, resultado, comentario):
    """Deja el reporte PROCESADO con estos totales y recalcula sus indicadores."""
    _exigir_balance_valido(totales)
    datos = dict(reporte.datos_extraidos_json or {})
    datos.update({campo: (float(v) if isinstance(v, Decimal) else v) for campo, v in totales.items()})
    datos.pop("sugerencias", None)
    reporte.datos_extraidos_json = datos
    reporte.estado_procesamiento = PROCESADO
    reporte.mensaje_error = None
    reporte.revision_resultado = resultado
    reporte.revisado_por = usuario
    reporte.revisado_en = timezone.now()
    reporte.comentario_revision = (comentario or "").strip() or None
    reporte.save()
    valores = {campo: datos.get(campo) for campo in CAMPOS_TOTALES}
    guardar_indicadores(reporte, valores, IndicatorEngine().calculate(valores)["indicators"])


@transaction.atomic
def aceptar(reporte, usuario, comentario="", peticion=None):
    anterior = _instantanea(reporte)
    _aceptar_con(reporte, totales_de(reporte), usuario, ReporteFinanciero.RevisionResultado.ACEPTADO, comentario)
    _registrar(reporte, peticion, usuario, anterior, "Reporte aceptado en revisión tal como estaba.")
    return reporte


@transaction.atomic
def corregir(reporte, usuario, totales=None, cuentas=None, comentario="", peticion=None):
    """Aplica los valores editados (totales y cuentas) y acepta el reporte."""
    totales = totales or {}
    cuentas = cuentas or []
    desconocidos = set(totales) - set(CAMPOS_TOTALES)
    if desconocidos:
        raise ErrorRevision(f"Campos no editables: {', '.join(sorted(desconocidos))}.")
    if not totales and not cuentas:
        raise ErrorRevision("No hay cambios para guardar.")
    if not (comentario or "").strip():
        raise ErrorRevision("Indica el motivo de la corrección.")

    anterior = _instantanea(reporte)
    nuevos_totales = totales_de(reporte)
    cambios_totales = {}
    for campo, valor in totales.items():
        nuevo = _decimal(valor)
        if nuevo != _decimal(nuevos_totales.get(campo)):
            cambios_totales[campo] = {"anterior": nuevos_totales.get(campo), "nuevo": float(nuevo) if nuevo is not None else None}
        nuevos_totales[campo] = nuevo

    cambios_cuentas = []
    por_id = {c.id_cuenta: c for c in reporte.cuentas.filter(id_cuenta__in=[c.get("id_cuenta") for c in cuentas])}
    for edicion in cuentas:
        cuenta = por_id.get(edicion.get("id_cuenta"))
        if cuenta is None:
            raise ErrorRevision(f"La cuenta {edicion.get('id_cuenta')} no pertenece a este reporte.")
        nuevo = _decimal(edicion.get("valor"))
        if nuevo is None:
            raise ErrorRevision(f"La cuenta {cuenta.codigo} necesita un valor.")
        if nuevo != cuenta.valor:
            cambios_cuentas.append({"codigo": cuenta.codigo, "anterior": float(cuenta.valor), "nuevo": float(nuevo)})
            cuenta.valor = nuevo
            cuenta.save(update_fields=["valor", "updated_at"])

    if not cambios_totales and not cambios_cuentas:
        raise ErrorRevision("Los valores enviados son iguales a los actuales.")

    _aceptar_con(reporte, nuevos_totales, usuario, ReporteFinanciero.RevisionResultado.CORREGIDO, comentario)
    _registrar(
        reporte, peticion, usuario, anterior,
        f"Reporte corregido en revisión: {len(cambios_totales)} totales y {len(cambios_cuentas)} cuentas.",
        extra={"cambios_totales": cambios_totales, "cambios_cuentas": cambios_cuentas},
    )
    return reporte


@transaction.atomic
def aplicar_sugerencia(reporte, usuario, indice=0, comentario="", peticion=None):
    sugerencias = (reporte.datos_extraidos_json or {}).get("sugerencias") or []
    if not isinstance(indice, int) or not 0 <= indice < len(sugerencias):
        raise ErrorRevision("La sugerencia indicada no existe para este reporte.")
    valores = sugerencias[indice].get("valores_sugeridos") or {}

    anterior = _instantanea(reporte)
    totales = totales_de(reporte)
    totales.update(valores)

    prefijos = []
    if set(valores) & set(CAMPOS_PASIVO):
        prefijos.append(PREFIJO_CUENTAS_PASIVO)
    if set(valores) & set(CAMPOS_PATRIMONIO):
        prefijos.append(PREFIJO_CUENTAS_PATRIMONIO)
    invertidas = 0
    for cuenta in reporte.cuentas.all():
        if cuenta.codigo.startswith(tuple(prefijos)):
            cuenta.valor = -cuenta.valor
            cuenta.save(update_fields=["valor", "updated_at"])
            invertidas += 1

    _aceptar_con(reporte, totales, usuario, ReporteFinanciero.RevisionResultado.SUGERENCIA, comentario)
    _registrar(
        reporte, peticion, usuario, anterior,
        f"Sugerencia de signo aplicada en revisión ({invertidas} cuentas invertidas).",
        extra={"sugerencia": sugerencias[indice].get("descripcion")},
    )
    return reporte


@transaction.atomic
def rechazar(reporte, usuario, motivo, peticion=None):
    motivo = (motivo or "").strip()
    if not motivo:
        raise ErrorRevision("Indica el motivo del rechazo.")
    anterior = _instantanea(reporte)
    reporte.estado_procesamiento = ERROR
    reporte.mensaje_error = f"Rechazado en revisión: {motivo}"
    reporte.revision_resultado = ReporteFinanciero.RevisionResultado.RECHAZADO
    reporte.revisado_por = usuario
    reporte.revisado_en = timezone.now()
    reporte.comentario_revision = motivo
    reporte.save()
    IndicadorFinanciero.objects.filter(reporte=reporte).delete()
    _registrar(reporte, peticion, usuario, anterior, f"Reporte rechazado en revisión: {motivo}")
    return reporte
