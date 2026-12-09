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
    hallazgos = hallazgos_de_reporte(reporte)
    verificacion = evaluar_verificacion(reporte, hallazgos)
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
        "cuentas": verificacion["cuentas"],
        "totales_verificacion": verificacion["totales"],
        "verificacion": verificacion["resumen"],
        "observaciones": list(datos.get("observaciones") or []),
        "sugerencias": list(datos.get("sugerencias") or []),
        "hallazgos": hallazgos,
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
    if ecuacion["diferencia"] is None:
        raise ErrorRevision(
            "Faltan totales para verificar la ecuación contable (activo, pasivo y patrimonio). "
            "Ingresa el total faltante o rechaza el reporte."
        )
    if not ecuacion["cuadra"]:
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
    _registrar(
        reporte, peticion, usuario, anterior, f"Reporte rechazado en revisión: {motivo}",
        extra={"decision": RECHAZAR, "motivo": motivo},
    )
    return reporte


# ──────────────────────────────────────────────────────────────
# Verificación por cuenta (asistente de carga, paso 3)
# ──────────────────────────────────────────────────────────────
#
# Cada cuenta y cada total llevan una etiqueta de confianza derivada de las
# reglas de la validación contable (nada inventado):
#   - INCONSISTENTE: activo negativo, total faltante, subtotales que no suman,
#     ecuación descuadrada o suma de las cuentas del rubro distinta del total.
#   - REVISAR: variación atípica del total del rubro o sugerencia de signo.
#   - CONFIABLE: ninguna de las anteriores.
# Una partida está pendiente si no es confiable y nadie decidió sobre ella.
# Cada decisión queda en la bitácora con la cuenta, la acción y los valores.

CONFIABLE = "CONFIABLE"
REVISAR = "REVISAR"
INCONSISTENTE = "INCONSISTENTE"

CONFIRMAR = "CONFIRMAR"
EDITAR = "EDITAR"
APLICAR_SIGNO = "APLICAR_SIGNO"
DESCARTAR = "DESCARTAR"
AGREGAR = "AGREGAR"
APLICAR_SUGERENCIA = "APLICAR_SUGERENCIA"
APROBAR = "APROBAR"
RECHAZAR = "RECHAZAR"
DECISIONES = (CONFIRMAR, EDITAR, APLICAR_SIGNO, DESCARTAR, AGREGAR, APLICAR_SUGERENCIA)

ACTIVO_CORRIENTE = "ACTIVO_CORRIENTE"
ACTIVO_NO_CORRIENTE = "ACTIVO_NO_CORRIENTE"
PASIVO_CORRIENTE = "PASIVO_CORRIENTE"
PASIVO_NO_CORRIENTE = "PASIVO_NO_CORRIENTE"
PATRIMONIO = "PATRIMONIO"
OTRAS = "OTRAS"

# Rubro (primer dígito del código) → total del rubro.
TOTAL_DEL_RUBRO = {"1": "total_activo", "2": "total_pasivo", "3": "total_patrimonio"}
NOMBRE_RUBRO = {"1": "activo", "2": "pasivo", "3": "patrimonio"}
CAMPOS_DEL_RUBRO = {
    "1": ("total_activo_corriente", "total_activo_no_corriente", "total_activo"),
    "2": CAMPOS_PASIVO,
    "3": CAMPOS_PATRIMONIO,
}
RUBRO_DEL_CAMPO = {campo: rubro for rubro, campos in CAMPOS_DEL_RUBRO.items() for campo in campos}
# En el plan de 7 dígitos, último código corriente del activo (1070000) y del pasivo (2080000).
ULTIMO_CORRIENTE_7_DIGITOS = {"1": 7, "2": 8}

Estado = CuentaReporte.EstadoVerificacion
ESTADO_POR_DECISION = {
    CONFIRMAR: Estado.CONFIRMADA,
    EDITAR: Estado.EDITADA,
    APLICAR_SIGNO: Estado.SIGNO_APLICADO,
    AGREGAR: Estado.AGREGADA,
}
CODIGO_VALIDO = 7


def grupo_de_cuenta(codigo, nombre=""):
    """Grupo del balance: activo/pasivo corriente o no corriente, o patrimonio.

    Primero se mira el nombre ("corto plazo", "largo plazo"); si no lo dice,
    el plan de cuentas: en 7 dígitos, 101–107 y 201–208 son corrientes; en 5 o
    menos, el segundo dígito 1 es corriente y 2 no corriente.
    """
    codigo = str(codigo)
    rubro = codigo[:1]
    if rubro == "3":
        return PATRIMONIO
    if rubro not in ("1", "2"):
        return OTRAS
    texto = (nombre or "").lower()
    if "largo plazo" in texto or "no corriente" in texto:
        largo = True
    elif "corto plazo" in texto or "corriente" in texto:
        largo = False
    elif len(codigo) == 7 and codigo[1:3].isdigit():
        largo = int(codigo[1:3]) > ULTIMO_CORRIENTE_7_DIGITOS[rubro]
    else:
        largo = len(codigo) > 1 and codigo[1] == "2"
    prefijo = "ACTIVO" if rubro == "1" else "PASIVO"
    return f"{prefijo}_{'NO_CORRIENTE' if largo else 'CORRIENTE'}"


def _campo_de_variacion(detalle):
    campo = (detalle or "").split(" ", 1)[0]
    return campo if campo in CAMPOS_TOTALES else None


def _tolerancia_suma(cantidad):
    # Cada cuenta del PDF viene redondeada a la unidad: hasta 0,5 por cuenta.
    return max(Decimal(TOLERANCIA_CONTABLE), Decimal("0.5") * cantidad)


def _verificacion_totales(reporte):
    return dict((reporte.datos_extraidos_json or {}).get("verificacion_totales") or {})


def evaluar_verificacion(reporte, hallazgos=None):
    """Confianza y decisión de cada cuenta y de cada total, y el resumen."""
    if hallazgos is None:
        hallazgos = hallazgos_de_reporte(reporte)
    datos = reporte.datos_extraidos_json or {}
    totales = totales_de(reporte)
    cuentas = list(reporte.cuentas.order_by("codigo"))

    # Motivos por rubro (aplican a todas sus cuentas) y por total.
    inconsistente_rubro = defaultdict(list)
    revisar_rubro = defaultdict(list)
    inconsistente_campo = defaultdict(list)
    revisar_campo = defaultdict(list)
    signo_sugerido = set()

    for campo in CAMPOS_TOTALES:
        if totales.get(campo) is None:
            inconsistente_campo[campo].append("Total faltante en la extracción.")
            inconsistente_rubro[RUBRO_DEL_CAMPO[campo]].append(f"Falta el total «{campo}».")
    for hallazgo in hallazgos:
        tipo = hallazgo["tipo"]
        if tipo == "ECUACION_CONTABLE":
            for campo in TOTAL_DEL_RUBRO.values():
                inconsistente_campo[campo].append("La ecuación contable no cuadra.")
        elif tipo in ("SUBTOTALES_ACTIVO", "SUBTOTALES_PASIVO"):
            rubro = "1" if tipo == "SUBTOTALES_ACTIVO" else "2"
            for campo in CAMPOS_DEL_RUBRO[rubro]:
                inconsistente_campo[campo].append(hallazgo["detalle"])
            inconsistente_rubro[rubro].append(hallazgo["detalle"])
        elif tipo == "VARIACION_ATIPICA":
            campo = _campo_de_variacion(hallazgo["detalle"])
            if campo:
                revisar_campo[campo].append(hallazgo["detalle"])
                revisar_rubro[RUBRO_DEL_CAMPO[campo]].append(hallazgo["detalle"])
    for campo in CAMPOS_TOTALES_ACTIVO_NEGATIVO:
        valor = totales.get(campo)
        if valor is not None and valor < 0:
            inconsistente_campo[campo].append("Total de activo negativo.")
    for sugerencia in datos.get("sugerencias") or []:
        for campo in (sugerencia.get("valores_sugeridos") or {}):
            if campo in RUBRO_DEL_CAMPO:
                revisar_campo[campo].append("Signo dudoso: hay una sugerencia del sistema.")
                rubro = RUBRO_DEL_CAMPO[campo]
                if rubro not in signo_sugerido:
                    revisar_rubro[rubro].append("Signo dudoso: hay una sugerencia de signo para el rubro.")
                signo_sugerido.add(rubro)

    rubros = {}
    for rubro, campo_total in TOTAL_DEL_RUBRO.items():
        del_rubro = [c for c in cuentas if c.codigo.startswith(rubro)]
        suma = sum((c.valor for c in del_rubro), Decimal("0"))
        total = totales.get(campo_total)
        diferencia = None if total is None or not del_rubro else suma - Decimal(str(total))
        cuadra = diferencia is None or abs(diferencia) <= _tolerancia_suma(len(del_rubro))
        if not cuadra:
            inconsistente_rubro[rubro].append(
                f"La suma de las cuentas del {NOMBRE_RUBRO[rubro]} ({float(round(suma, 2))}) "
                f"no coincide con el total ({total})."
            )
        rubros[NOMBRE_RUBRO[rubro]] = {
            "suma_cuentas": float(round(suma, 2)),
            "total": total,
            "diferencia": None if diferencia is None else float(round(diferencia, 2)),
            "cuadra": cuadra,
            "cantidad": len(del_rubro),
        }

    def _nivel(inconsistentes, revisables):
        if inconsistentes:
            return INCONSISTENTE, inconsistentes
        if revisables:
            return REVISAR, revisables
        return CONFIABLE, []

    filas_cuentas = []
    for cuenta in cuentas:
        rubro = cuenta.codigo[:1]
        propios = []
        if rubro == PREFIJO_CUENTAS_ACTIVO and cuenta.valor < 0:
            propios.append("Cuenta de activo con valor negativo.")
        nivel, motivos = _nivel(propios + inconsistente_rubro.get(rubro, []), revisar_rubro.get(rubro, []))
        filas_cuentas.append({
            "id_cuenta": cuenta.id_cuenta,
            "codigo": cuenta.codigo,
            "nombre": cuenta.nombre,
            "valor": float(cuenta.valor),
            "grupo": grupo_de_cuenta(cuenta.codigo, cuenta.nombre),
            "confianza": nivel,
            "motivos": motivos,
            "estado_verificacion": cuenta.estado_verificacion,
            "valor_original": float(cuenta.valor_original) if cuenta.valor_original is not None else None,
            "signo_sugerido": rubro in signo_sugerido,
        })

    decisiones_totales = _verificacion_totales(reporte)
    filas_totales = {}
    for campo in CAMPOS_TOTALES:
        nivel, motivos = _nivel(inconsistente_campo.get(campo, []), revisar_campo.get(campo, []))
        decision = decisiones_totales.get(campo) or {}
        filas_totales[campo] = {
            "confianza": nivel,
            "motivos": motivos,
            "estado_verificacion": decision.get("estado", Estado.PENDIENTE.value),
            "valor_original": decision.get("valor_original"),
            "valor_sugerido": next(
                (s["valores_sugeridos"][campo] for s in datos.get("sugerencias") or []
                 if campo in (s.get("valores_sugeridos") or {})),
                None,
            ),
        }

    def _pendiente(fila):
        return fila["confianza"] != CONFIABLE and fila["estado_verificacion"] == Estado.PENDIENTE

    partidas = filas_cuentas + list(filas_totales.values())
    return {
        "cuentas": filas_cuentas,
        "totales": filas_totales,
        "resumen": {
            "total": len(partidas),
            "revisables": sum(1 for f in partidas if f["confianza"] != CONFIABLE),
            "pendientes": sum(1 for f in partidas if _pendiente(f)),
            "editable": reporte_admite_decisiones(reporte),
            "rubros": rubros,
            "con_cambios": _hubo_cambios(reporte),
        },
    }


CAMPOS_TOTALES_ACTIVO_NEGATIVO = ("total_activo", "total_activo_corriente", "total_activo_no_corriente")


def reporte_admite_decisiones(reporte):
    """En revisión, o procesado con hallazgos que nadie revisó todavía."""
    if reporte.estado_procesamiento == REVISION:
        return True
    return reporte.estado_procesamiento == PROCESADO and not reporte.revision_resultado


def _hubo_cambios(reporte):
    cambiadas = reporte.cuentas.exclude(
        estado_verificacion__in=(Estado.PENDIENTE, Estado.CONFIRMADA)
    ).exists()
    return cambiadas or any(
        d.get("estado") not in (Estado.PENDIENTE, Estado.CONFIRMADA)
        for d in _verificacion_totales(reporte).values()
    ) or bool((reporte.datos_extraidos_json or {}).get("cuentas_descartadas"))


def _numero(valor):
    return float(valor) if isinstance(valor, Decimal) else valor


def _pasar_a_verificacion_por_cambio(reporte):
    """Un cambio de valores invalida los indicadores: el reporte queda EN
    REVISIÓN hasta que se apruebe (así aparece en la cola si se sale a mitad)."""
    if reporte.estado_procesamiento != REVISION:
        reporte.estado_procesamiento = REVISION
        reporte.mensaje_error = "En verificación: hay valores modificados sin aprobar."
        reporte.save(update_fields=["estado_procesamiento", "mensaje_error", "updated_at"])
    IndicadorFinanciero.objects.filter(reporte=reporte).delete()


def _registrar_decision(reporte, usuario, peticion, decision, partida, anterior, nuevo, descripcion, extra=None):
    """Una fila de bitácora por decisión: reporte (id_registro), cuenta, acción,
    valor anterior y nuevo; el usuario y la fecha los pone la bitácora."""
    registrar_evento(
        ACCION_BITACORA, TABLA, reporte.pk,
        anterior={"cuenta": partida, "valor": _numero(anterior)},
        nuevo={"decision": decision, "cuenta": partida, "valor": _numero(nuevo), **(extra or {})},
        descripcion=descripcion,
        usuario=usuario,
        peticion=peticion,
        modulo="reportes",
    )


def _cuenta_del_reporte(reporte, id_cuenta):
    try:
        return reporte.cuentas.get(id_cuenta=int(id_cuenta))
    except (CuentaReporte.DoesNotExist, TypeError, ValueError):
        raise ErrorRevision(f"La cuenta {id_cuenta} no pertenece a este reporte.")


def _decidir_total(reporte, usuario, peticion, decision, campo, valor):
    if campo not in CAMPOS_TOTALES:
        raise ErrorRevision(f"Total desconocido: {campo!r}.")
    datos = dict(reporte.datos_extraidos_json or {})
    decisiones = _verificacion_totales(reporte)
    actual = datos.get(campo)
    previa = decisiones.get(campo) or {}
    if decision == CONFIRMAR:
        if actual is None:
            raise ErrorRevision("No se puede confirmar un total vacío: ingresa su valor con «Editar».")
        nuevo = actual
    elif decision == EDITAR:
        nuevo = _decimal(valor)
        if nuevo is None:
            raise ErrorRevision("Indica el nuevo valor del total.")
    elif decision == APLICAR_SIGNO:
        sugerido = next(
            (s["valores_sugeridos"][campo] for s in datos.get("sugerencias") or []
             if campo in (s.get("valores_sugeridos") or {})),
            None,
        )
        if sugerido is None:
            raise ErrorRevision("No hay una sugerencia de signo para este total.")
        nuevo = _decimal(sugerido)
    else:
        raise ErrorRevision("Acción no válida para un total.")

    estado = ESTADO_POR_DECISION[decision].value
    registro = {"estado": estado}
    if decision != CONFIRMAR:
        registro["valor_original"] = previa.get("valor_original", actual)
        datos[campo] = float(nuevo)
    elif "valor_original" in previa:
        registro["valor_original"] = previa["valor_original"]
        registro["estado"] = previa.get("estado", estado)
    decisiones[campo] = registro
    datos["verificacion_totales"] = decisiones
    reporte.datos_extraidos_json = datos
    reporte.save(update_fields=["datos_extraidos_json", "updated_at"])
    if decision != CONFIRMAR:
        _pasar_a_verificacion_por_cambio(reporte)
    _registrar_decision(
        reporte, usuario, peticion, decision, campo, actual, nuevo,
        f"Verificación: total {campo} — {decision.lower().replace('_', ' ')} "
        f"({actual} → {_numero(nuevo)}).",
    )


def _decidir_cuenta(reporte, usuario, peticion, decision, cuenta, valor=None):
    anterior = cuenta.valor
    partida = f"{cuenta.codigo} {cuenta.nombre}"
    if decision == CONFIRMAR:
        if cuenta.estado_verificacion == Estado.PENDIENTE:
            cuenta.estado_verificacion = Estado.CONFIRMADA
            cuenta.save(update_fields=["estado_verificacion", "updated_at"])
        nuevo = anterior
    elif decision in (EDITAR, APLICAR_SIGNO):
        if decision == EDITAR:
            nuevo = _decimal(valor)
            if nuevo is None:
                raise ErrorRevision(f"La cuenta {cuenta.codigo} necesita un valor.")
        else:
            datos = reporte.datos_extraidos_json or {}
            rubros = {
                RUBRO_DEL_CAMPO[c] for s in datos.get("sugerencias") or []
                for c in (s.get("valores_sugeridos") or {}) if c in RUBRO_DEL_CAMPO
            }
            if cuenta.codigo[:1] not in rubros:
                raise ErrorRevision(f"No hay una sugerencia de signo para la cuenta {cuenta.codigo}.")
            nuevo = -anterior
        if cuenta.valor_original is None:
            cuenta.valor_original = anterior
        cuenta.valor = nuevo
        cuenta.estado_verificacion = ESTADO_POR_DECISION[decision]
        cuenta.save(update_fields=["valor", "valor_original", "estado_verificacion", "updated_at"])
        _pasar_a_verificacion_por_cambio(reporte)
    elif decision == DESCARTAR:
        nuevo = None
        datos = dict(reporte.datos_extraidos_json or {})
        datos["cuentas_descartadas"] = list(datos.get("cuentas_descartadas") or []) + [
            {"codigo": cuenta.codigo, "nombre": cuenta.nombre, "valor": float(anterior)}
        ]
        reporte.datos_extraidos_json = datos
        reporte.save(update_fields=["datos_extraidos_json", "updated_at"])
        cuenta.delete()
        _pasar_a_verificacion_por_cambio(reporte)
    else:
        raise ErrorRevision("Acción no válida para una cuenta.")
    _registrar_decision(
        reporte, usuario, peticion, decision, partida, anterior, nuevo,
        f"Verificación: cuenta {partida} — {decision.lower().replace('_', ' ')} "
        f"({_numero(anterior)} → {_numero(nuevo) if nuevo is not None else 'descartada'}).",
    )


def _agregar_cuenta(reporte, usuario, peticion, codigo, nombre, valor):
    codigo = str(codigo or "").strip()
    nombre = str(nombre or "").strip()
    if not codigo.isdigit() or not 1 <= len(codigo) <= CODIGO_VALIDO or codigo[0] not in TOTAL_DEL_RUBRO:
        raise ErrorRevision("El código debe tener hasta 7 dígitos y empezar con 1, 2 o 3.")
    if not nombre:
        raise ErrorRevision("Indica el nombre de la cuenta.")
    nuevo = _decimal(valor)
    if nuevo is None:
        raise ErrorRevision("Indica el valor de la cuenta.")
    if reporte.cuentas.filter(codigo=codigo).exists():
        raise ErrorRevision(f"El reporte ya tiene la cuenta {codigo}.")
    CuentaReporte.objects.create(
        reporte=reporte, codigo=codigo, nombre=nombre[:255], valor=nuevo,
        estado_verificacion=Estado.AGREGADA,
    )
    _pasar_a_verificacion_por_cambio(reporte)
    partida = f"{codigo} {nombre}"
    _registrar_decision(
        reporte, usuario, peticion, AGREGAR, partida, None, nuevo,
        f"Verificación: cuenta {partida} agregada a mano con valor {_numero(nuevo)}.",
    )


def _aplicar_sugerencia_en_verificacion(reporte, usuario, peticion, indice):
    """Aplica la sugerencia de signo a los totales y a las cuentas pendientes de
    los rubros afectados, sin aprobar el periodo."""
    sugerencias = (reporte.datos_extraidos_json or {}).get("sugerencias") or []
    if not isinstance(indice, int) or not 0 <= indice < len(sugerencias):
        raise ErrorRevision("La sugerencia indicada no existe para este reporte.")
    valores = sugerencias[indice].get("valores_sugeridos") or {}
    rubros = {RUBRO_DEL_CAMPO[c] for c in valores if c in RUBRO_DEL_CAMPO}
    for campo in valores:
        if campo in CAMPOS_TOTALES:
            _decidir_total(reporte, usuario, peticion, APLICAR_SIGNO, campo, None)
    for cuenta in reporte.cuentas.filter(estado_verificacion=Estado.PENDIENTE).order_by("codigo"):
        if cuenta.codigo[:1] in rubros:
            _decidir_cuenta(reporte, usuario, peticion, APLICAR_SIGNO, cuenta)


@transaction.atomic
def decidir(reporte, usuario, decision, peticion=None, **datos):
    """Registra una decisión de la verificación sin aprobar el periodo.

    ``datos``: ``id_cuenta`` o ``ids_cuenta`` (lista, solo para confirmar),
    ``campo`` (un total), ``valor``, ``codigo`` y ``nombre`` (agregar) o
    ``indice`` (aplicar la sugerencia en bloque).
    """
    if decision not in DECISIONES:
        raise ErrorRevision(f"Acción desconocida: {decision!r}.")
    reporte = ReporteFinanciero.objects.select_for_update().select_related("empresa").get(pk=reporte.pk)
    if not reporte_admite_decisiones(reporte):
        raise ErrorRevision("Este reporte ya no admite decisiones de verificación.")

    if decision == AGREGAR:
        _agregar_cuenta(reporte, usuario, peticion, datos.get("codigo"), datos.get("nombre"), datos.get("valor"))
    elif decision == APLICAR_SUGERENCIA:
        try:
            indice = int(datos.get("indice", 0))
        except (TypeError, ValueError):
            raise ErrorRevision("Índice de sugerencia inválido.")
        _aplicar_sugerencia_en_verificacion(reporte, usuario, peticion, indice)
    elif datos.get("campo"):
        _decidir_total(reporte, usuario, peticion, decision, datos["campo"], datos.get("valor"))
    elif decision == CONFIRMAR and isinstance(datos.get("ids_cuenta"), list):
        for id_cuenta in datos["ids_cuenta"]:
            _decidir_cuenta(reporte, usuario, peticion, CONFIRMAR, _cuenta_del_reporte(reporte, id_cuenta))
    else:
        cuenta = _cuenta_del_reporte(reporte, datos.get("id_cuenta"))
        _decidir_cuenta(reporte, usuario, peticion, decision, cuenta, datos.get("valor"))
    return reporte


@transaction.atomic
def aprobar(reporte, usuario, comentario="", peticion=None):
    """"Aprobar periodo": exige la ecuación cuadrada y ninguna partida pendiente."""
    reporte = ReporteFinanciero.objects.select_for_update().select_related("empresa").get(pk=reporte.pk)
    if not reporte_admite_decisiones(reporte):
        raise ErrorRevision("Este reporte ya no admite decisiones de verificación.")
    _exigir_balance_valido(totales_de(reporte))
    pendientes = evaluar_verificacion(reporte)["resumen"]["pendientes"]
    if pendientes:
        raise ErrorRevision(f"Quedan {pendientes} cuentas sin resolver.")
    anterior = _instantanea(reporte)
    resultado = (
        ReporteFinanciero.RevisionResultado.CORREGIDO if _hubo_cambios(reporte)
        else ReporteFinanciero.RevisionResultado.ACEPTADO
    )
    _aceptar_con(reporte, totales_de(reporte), usuario, resultado, comentario)
    _registrar(
        reporte, peticion, usuario, anterior,
        f"Periodo aprobado en la verificación ({resultado.label.lower()}).",
        extra={"decision": APROBAR},
    )
    return reporte


def pasar_a_verificacion(reporte, motivo):
    """Deja EN REVISIÓN un periodo recién procesado que requiere verificación
    (tiene hallazgos o la aprobación automática está desactivada)."""
    reporte.estado_procesamiento = REVISION
    reporte.mensaje_error = motivo
    reporte.save(update_fields=["estado_procesamiento", "mensaje_error", "updated_at"])
    IndicadorFinanciero.objects.filter(reporte=reporte).delete()


def linea_de_tiempo(reporte):
    """Etapas de la última ejecución que procesó el reporte, sus hallazgos y
    las decisiones de la bitácora, en orden cronológico."""
    from apps.audit.models import BitacoraSistema
    from apps.processing.models import EjecucionPipeline

    ultima = None
    for ejecucion in EjecucionPipeline.objects.filter(empresa=reporte.empresa).order_by("-fecha_inicio")[:50]:
        periodo = next(
            (p for p in ejecucion.periodos or []
             if p.get("id_reporte") == reporte.pk
             or (p.get("gestion"), p.get("trimestre")) == (reporte.gestion, reporte.trimestre)),
            None,
        )
        if periodo is not None:
            ultima = {
                "id_ejecucion": ejecucion.pk,
                "fecha_inicio": ejecucion.fecha_inicio,
                "fecha_fin": ejecucion.fecha_fin,
                "usuario": getattr(ejecucion.usuario, "username", None),
                "estado": periodo.get("estado"),
                "mensaje": periodo.get("mensaje", ""),
                "aprobado_por_regla": periodo.get("aprobado_por_regla", False),
                "etapas": periodo.get("etapas", []),
            }
            break
    eventos = BitacoraSistema.objects.filter(
        tabla=TABLA, id_registro=str(reporte.pk)
    ).order_by("fecha", "id_bitacora")
    return {
        "id_reporte": reporte.pk,
        "empresa": reporte.empresa.codigo_bbv,
        "gestion": reporte.gestion,
        "trimestre": reporte.trimestre,
        "estado_procesamiento": reporte.estado_procesamiento,
        "mensaje_error": reporte.mensaje_error,
        "ejecucion": ultima,
        "hallazgos": hallazgos_de_reporte(reporte) if reporte.estado_procesamiento in (PROCESADO, REVISION) else [],
        "eventos": [
            {
                "id": e.id_bitacora,
                "fecha": e.fecha,
                "usuario": e.usuario_nombre or None,
                "accion": e.accion,
                "decision": (e.valor_nuevo or {}).get("decision") if isinstance(e.valor_nuevo, dict) else None,
                "cuenta": (e.valor_nuevo or {}).get("cuenta") if isinstance(e.valor_nuevo, dict) else None,
                "valor_anterior": (e.valor_anterior or {}).get("valor") if isinstance(e.valor_anterior, dict) else None,
                "valor_nuevo": (e.valor_nuevo or {}).get("valor") if isinstance(e.valor_nuevo, dict) else None,
                "motivo": (e.valor_nuevo or {}).get("motivo") if isinstance(e.valor_nuevo, dict) else None,
                "descripcion": e.descripcion,
            }
            for e in eventos
        ],
    }
