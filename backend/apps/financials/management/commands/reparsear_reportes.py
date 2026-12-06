import os

from django.core.management.base import BaseCommand, CommandError

from apps.financials.models import Empresa, ReporteFinanciero
from services.analytics.indicator_engine import IndicatorEngine
from services.ingestion.cleaners import DataCleaner
from services.ingestion.pdf_parser import PDFParser
from services.ingestion.procesamiento import PROCESADO, RECHAZADO_FECHA, REVISION, procesar_pdf


class Command(BaseCommand):
    """
    Reprocesa desde disco (sin volver a descargar) todos los PDF guardados con
    el parser actual: actualiza cuentas, totales, unidad e indicadores y aplica
    la validación de fecha del encabezado. Es idempotente: correrlo varias
    veces deja el mismo resultado.

    Si el PDF no corresponde al (gestión, trimestre) del reporte, este queda en
    ERROR y se borran sus cuentas e indicadores. Si el pasivo total es negativo
    o la ecuación contable no cuadra, queda EN REVISIÓN con los valores
    originales y sin indicadores. Con --dry-run no se escribe nada en la base
    de datos.
    """

    help = "Reprocesa desde disco los PDF ya descargados con el parser actual."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Solo muestra qué pasaría, sin guardar.")
        parser.add_argument("--empresa", help="Código BBV de la empresa (p. ej. DIN).")

    def handle(self, *args, **options):
        dry_run = options["dry_run"]
        codigo = (options.get("empresa") or "").strip().upper()

        reportes = ReporteFinanciero.objects.filter(ruta_archivo__isnull=False).exclude(
            ruta_archivo=""
        ).select_related("empresa").order_by("empresa__codigo_bbv", "gestion", "trimestre")

        if codigo:
            if not Empresa.objects.filter(codigo_bbv=codigo).exists():
                raise CommandError(f"No existe una empresa con código {codigo}.")
            reportes = reportes.filter(empresa__codigo_bbv=codigo)

        componentes = {"parser": PDFParser(), "cleaner": DataCleaner(), "engine": IndicatorEngine()}
        procesados = en_revision = rechazados = errores = 0

        for reporte in reportes.iterator():
            etiqueta = f"{reporte.empresa.codigo_bbv} {reporte.gestion}-T{reporte.trimestre}"

            if not os.path.exists(reporte.ruta_archivo):
                self.stderr.write(f"[FALTA PDF] {etiqueta} -> {reporte.ruta_archivo}")
                errores += 1
                continue

            resultado = procesar_pdf(reporte, reporte.ruta_archivo, guardar=not dry_run, **componentes)

            if resultado["estado"] == PROCESADO:
                procesados += 1
                observaciones = resultado["clean_result"]["observaciones"]
                if observaciones:
                    self.stdout.write(f"[OBSERVADO] {etiqueta}: {len(observaciones)} observación(es)")
            elif resultado["estado"] == REVISION:
                en_revision += 1
                sugerencias = resultado["clean_result"]["sugerencias"]
                self.stdout.write(self.style.WARNING(
                    f"[REVISION] {etiqueta}: {resultado['error']}"
                    + (f" Sugerencia: {sugerencias[0]['descripcion']}" if sugerencias else "")
                ))
            elif resultado["estado"] == RECHAZADO_FECHA:
                rechazados += 1
                self.stdout.write(self.style.WARNING(f"[RECHAZADO] {etiqueta}: {resultado['error']}"))
            else:
                errores += 1
                self.stderr.write(f"[ERROR] {etiqueta}: {resultado['error']}")

        self.stdout.write(self.style.SUCCESS(
            f"Procesados: {procesados} | En revisión: {en_revision} | "
            f"Rechazados por fecha: {rechazados} | Errores: {errores}"
            + (" (DRY RUN, nada se guardó)" if dry_run else "")
        ))
