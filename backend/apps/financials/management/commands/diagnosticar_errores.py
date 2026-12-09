"""Clasifica los reportes en ERROR según si el PDF existe en la BBV.

    python manage.py diagnosticar_errores
    python manage.py diagnosticar_errores --empresa SOF --sin-diagnostico

Una petición HEAD (timeout de 10 s) por cada URL que prueba el descargador,
sin reintentos. No cambia el estado ERROR: solo guarda `diagnostico_error`.
"""
from django.core.management.base import BaseCommand

from apps.financials.models import ReporteFinanciero
from services.ingestion import diagnostico_errores as diagnostico


class Command(BaseCommand):
    help = "Diagnostica los reportes en ERROR: «No publicado por la BBV» o «Reintentable»."

    def add_arguments(self, parser):
        parser.add_argument("--empresa", help="Código BBV de una sola empresa.")
        parser.add_argument(
            "--sin-diagnostico", action="store_true",
            help="Solo los reportes que todavía no tienen diagnóstico.",
        )
        parser.add_argument("--timeout", type=float, default=diagnostico.TIMEOUT_HEAD, help="Segundos por petición HEAD.")

    def handle(self, *args, **opciones):
        reportes = ReporteFinanciero.objects.filter(estado_procesamiento="ERROR", tipo_periodo="TRIMESTRAL")
        if opciones["empresa"]:
            reportes = reportes.filter(empresa__codigo_bbv=opciones["empresa"].upper())
        if opciones["sin_diagnostico"]:
            reportes = reportes.filter(diagnostico_error__isnull=True)
        total = reportes.count()
        self.stdout.write(f"Reportes en ERROR a diagnosticar: {total}")

        etiquetas = dict(ReporteFinanciero.DiagnosticoError.choices)

        def al_avanzar(reporte, resultado):
            texto = etiquetas.get(resultado, "Sin clasificar (la BBV no respondió)")
            self.stdout.write(f"  {reporte.empresa.codigo_bbv} {reporte.gestion}-T{reporte.trimestre}: {texto}")

        conteos = diagnostico.diagnosticar_reportes(reportes, timeout=opciones["timeout"], al_avanzar=al_avanzar)
        self.stdout.write(self.style.SUCCESS(
            f"No publicado por la BBV: {conteos['NO_PUBLICADO_BBV']} · "
            f"Reintentable: {conteos['REINTENTABLE']} · "
            f"Sin clasificar: {conteos[diagnostico.SIN_CLASIFICAR]}"
        ))
