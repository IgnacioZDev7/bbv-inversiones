"""Diagnóstico de los reportes en ERROR: ¿el PDF existe en la BBV?

Para cada reporte se hace una petición HEAD (timeout de 10 s, sin reintentos)
a las mismas URL que prueba el descargador, en el mismo orden:
- alguna responde 200 → REINTENTABLE: el PDF existe y la falla fue del pipeline.
- todas responden 404/410 → NO_PUBLICADO_BBV: la BBV nunca lo publicó; no es
  una falla del pipeline.
- cualquier otro caso (timeout, error de red, 5xx, 403…) → sin clasificar: se
  deja el diagnóstico anterior tal cual.

El estado ERROR del reporte no cambia; solo se guarda la clasificación.
"""
import logging

import requests
from django.utils import timezone

from apps.financials.models import ReporteFinanciero
from services.ingestion.bbv_downloader import BBVDownloader

logger = logging.getLogger(__name__)

TIMEOUT_HEAD = 10
NO_EXISTE = (404, 410)
SIN_CLASIFICAR = "SIN_CLASIFICAR"

Diagnostico = ReporteFinanciero.DiagnosticoError


def pdf_existe(urls, sesion=None, timeout=TIMEOUT_HEAD):
    """True si alguna URL responde 200; False si todas responden 404/410;
    None si no se puede afirmar ninguna de las dos cosas."""
    cliente = sesion or requests
    cabeceras = BBVDownloader().headers
    indeterminado = False
    for url in urls:
        try:
            respuesta = cliente.head(url, headers=cabeceras, timeout=timeout, allow_redirects=True)
        except requests.RequestException as error:
            logger.info("HEAD sin respuesta para %s: %s", url, error)
            indeterminado = True
            continue
        if respuesta.status_code == 200:
            return True
        if respuesta.status_code not in NO_EXISTE:
            indeterminado = True
    return None if indeterminado else False


def clasificar(reporte, sesion=None, timeout=TIMEOUT_HEAD):
    """Diagnóstico del reporte (sin guardarlo) o None si no se pudo clasificar."""
    urls = [url for _, url in BBVDownloader().urls_candidatas(
        reporte.empresa.codigo_bbv, reporte.gestion, reporte.trimestre
    )]
    if not urls:
        return None
    existe = pdf_existe(urls, sesion=sesion, timeout=timeout)
    if existe is None:
        return None
    return Diagnostico.REINTENTABLE if existe else Diagnostico.NO_PUBLICADO_BBV


def diagnosticar_reportes(reportes=None, sesion=None, timeout=TIMEOUT_HEAD, al_avanzar=None):
    """Clasifica cada reporte en ERROR una sola vez y guarda el resultado.

    Devuelve los conteos {NO_PUBLICADO_BBV, REINTENTABLE, SIN_CLASIFICAR}.
    """
    if reportes is None:
        reportes = ReporteFinanciero.objects.filter(estado_procesamiento="ERROR", tipo_periodo="TRIMESTRAL")
    reportes = reportes.filter(estado_procesamiento="ERROR", trimestre__isnull=False).select_related("empresa")
    conteos = {Diagnostico.NO_PUBLICADO_BBV.value: 0, Diagnostico.REINTENTABLE.value: 0, SIN_CLASIFICAR: 0}
    propia = sesion is None
    sesion = sesion or requests.Session()
    try:
        for reporte in reportes.order_by("empresa__codigo_bbv", "gestion", "trimestre"):
            diagnostico = clasificar(reporte, sesion=sesion, timeout=timeout)
            if diagnostico is None:
                conteos[SIN_CLASIFICAR] += 1
            else:
                conteos[diagnostico.value] += 1
                ReporteFinanciero.objects.filter(pk=reporte.pk).update(
                    diagnostico_error=diagnostico.value, fecha_diagnostico_error=timezone.now()
                )
            if al_avanzar is not None:
                al_avanzar(reporte, diagnostico)
    finally:
        if propia:
            sesion.close()
    return conteos
