"""Pasos de procesamiento de un PDF ya descargado, compartidos por el pipeline
(descarga + proceso) y el comando reparsear_reportes (proceso desde disco)."""
from django.db import transaction

from apps.analytics.models import IndicadorFinanciero
from apps.financials.models import CuentaReporte
from services.analytics.indicator_engine import IndicatorEngine
from services.analytics.persistencia_indicadores import guardar_indicadores
from services.ingestion.cleaners import DataCleaner
from services.ingestion.pdf_parser import PDFParser

PROCESADO = "PROCESADO"
REVISION = "REVISION"
RECHAZADO_FECHA = "RECHAZADO_FECHA"
ERROR = "ERROR"


def validar_periodo(parse_result, gestion, trimestre):
    """Mensaje de rechazo si la fecha del encabezado no es del periodo pedido.

    Si el encabezado no trae fecha no se puede validar: no se rechaza (queda
    una observación del parser).
    """
    fecha = parse_result.get("fecha_publicacion")
    if not fecha:
        return None
    periodo_pdf = (parse_result.get("gestion"), parse_result.get("trimestre"))
    if periodo_pdf == (gestion, trimestre):
        return None
    return (
        f"Archivo rechazado: el encabezado del PDF dice {fecha} "
        f"(gestión {periodo_pdf[0]}, trimestre {periodo_pdf[1]}), pero se pidió "
        f"la gestión {gestion}, trimestre {trimestre}."
    )


def descartar_datos_derivados(reporte):
    """Borra cuentas e indicadores del reporte (p. ej. de un PDF de otro periodo)."""
    CuentaReporte.objects.filter(reporte=reporte).delete()
    IndicadorFinanciero.objects.filter(reporte=reporte).delete()


@transaction.atomic
def marcar_error(reporte, mensaje, datos_json=None):
    """Deja el reporte en ERROR y borra cuentas e indicadores derivados del PDF.

    ``datos_json`` permite conservar los totales extraídos para diagnóstico
    (p. ej. un balance descuadrado); por defecto se limpian.
    """
    reporte.estado_procesamiento = "ERROR"
    reporte.mensaje_error = mensaje
    reporte.datos_extraidos_json = datos_json
    descartar_datos_derivados(reporte)
    reporte.save()


def armar_datos_json(parse_result, clean_result=None):
    """Los 7 totales (compatibilidad) más las observaciones para revisión.

    Si la limpieza fue exitosa se guardan los totales limpios (los mismos que
    alimentan los indicadores); si no, los extraídos, para diagnóstico.
    """
    observaciones = list(parse_result.get("observaciones") or [])
    totales = parse_result["valores_brutos"]
    if clean_result:
        observaciones += clean_result.get("observaciones") or []
        totales = clean_result["valores_limpios"]
    return {**totales, "observaciones": observaciones}


def requiere_revision(clean_result):
    """True si la limpieza encontró motivos para dejar el reporte EN REVISIÓN."""
    return bool(clean_result.get("motivos_revision"))


def mensaje_de_revision(clean_result):
    """Texto para ``mensaje_error`` con los motivos de la revisión."""
    return "Reporte en revisión: " + " ".join(clean_result["motivos_revision"])


def _guardar_datos_y_cuentas(reporte, parse_result, clean_result, estado, mensaje, datos_json):
    reporte.fecha_publicacion = parse_result.get("fecha_publicacion")
    reporte.unidad = parse_result.get("unidad")
    reporte.datos_extraidos_json = datos_json
    reporte.estado_procesamiento = estado
    reporte.mensaje_error = mensaje
    reporte.save()

    CuentaReporte.objects.filter(reporte=reporte).delete()
    CuentaReporte.objects.bulk_create([
        CuentaReporte(reporte=reporte, codigo=c["codigo"], nombre=c["nombre"], valor=c["valor"])
        for c in clean_result.get("cuentas", [])
    ])


@transaction.atomic
def guardar_reporte_procesado(reporte, parse_result, clean_result, calc_result):
    """Persiste de forma idempotente totales, unidad, cuentas e indicadores."""
    _guardar_datos_y_cuentas(
        reporte, parse_result, clean_result, PROCESADO, None,
        armar_datos_json(parse_result, clean_result),
    )
    return guardar_indicadores(reporte, clean_result["valores_limpios"], calc_result["indicators"])


@transaction.atomic
def guardar_reporte_en_revision(reporte, parse_result, clean_result):
    """Deja el reporte EN REVISIÓN con los totales y cuentas originales del PDF.

    No se calculan indicadores y se borran los de un procesamiento anterior.
    Las sugerencias de cambio de signo se guardan en ``datos_extraidos_json``
    pero no se aplican.
    """
    datos_json = {
        **armar_datos_json(parse_result, clean_result),
        "sugerencias": clean_result.get("sugerencias") or [],
    }
    _guardar_datos_y_cuentas(
        reporte, parse_result, clean_result, REVISION, mensaje_de_revision(clean_result), datos_json,
    )
    IndicadorFinanciero.objects.filter(reporte=reporte).delete()


def procesar_pdf(reporte, ruta_pdf, guardar=True, parser=None, cleaner=None, engine=None):
    """Parsea, valida el periodo, limpia, calcula y (si ``guardar``) persiste.

    Devuelve ``{'estado': PROCESADO | REVISION | RECHAZADO_FECHA | ERROR, 'error': str|None, ...}``.
    Con ``guardar=False`` no escribe nada en la base de datos.
    """
    parser = parser or PDFParser()
    cleaner = cleaner or DataCleaner()
    engine = engine or IndicatorEngine()

    parse_result = parser.parse(ruta_pdf)
    if not parse_result["success"]:
        if guardar:
            marcar_error(reporte, parse_result.get("error"))
        return {"estado": ERROR, "error": parse_result.get("error")}

    rechazo = validar_periodo(parse_result, reporte.gestion, reporte.trimestre)
    if rechazo:
        if guardar:
            marcar_error(reporte, rechazo)
        return {"estado": RECHAZADO_FECHA, "error": rechazo, "parse_result": parse_result}

    clean_result = cleaner.clean(parse_result["valores_brutos"], cuentas=parse_result["cuentas"])
    if not clean_result["success"]:
        if guardar:
            marcar_error(reporte, clean_result.get("error"), datos_json=armar_datos_json(parse_result))
        return {"estado": ERROR, "error": clean_result.get("error"), "parse_result": parse_result}

    if requiere_revision(clean_result):
        if guardar:
            guardar_reporte_en_revision(reporte, parse_result, clean_result)
        return {
            "estado": REVISION,
            "error": mensaje_de_revision(clean_result),
            "parse_result": parse_result,
            "clean_result": clean_result,
        }

    calc_result = engine.calculate(clean_result["valores_limpios"])
    if guardar:
        guardar_reporte_procesado(reporte, parse_result, clean_result, calc_result)
    return {
        "estado": PROCESADO,
        "error": None,
        "parse_result": parse_result,
        "clean_result": clean_result,
    }
