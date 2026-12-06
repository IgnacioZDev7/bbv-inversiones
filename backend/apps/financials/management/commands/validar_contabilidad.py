from decimal import Decimal, InvalidOperation

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.financials.models import Empresa, ReporteFinanciero
from services.ingestion.informe_validacion import contar_por_regla, escribir_csv, escribir_markdown
from services.ingestion.validacion_contable import (
    TOLERANCIA_CONTABLE,
    UMBRAL_VARIACION,
    ReporteValidable,
    validar_serie,
)


def _decimal_argumento(texto):
    try:
        return Decimal(texto)
    except InvalidOperation:
        raise CommandError(f"Número inválido: {texto}.")


def a_reporte_validable(reporte):
    return ReporteValidable(
        empresa=reporte.empresa.codigo_bbv,
        gestion=reporte.gestion,
        trimestre=reporte.trimestre,
        totales=reporte.datos_extraidos_json or {},
        cuentas=[(c.codigo, c.nombre, c.valor) for c in reporte.cuentas.all()],
    )


class Command(BaseCommand):
    """
    Valida la consistencia contable de los reportes PROCESADOS: ecuación
    contable, subtotales, variaciones atípicas entre trimestres consecutivos,
    huecos en la serie, activos y patrimonios negativos y totales faltantes.

    Solo lee la base de datos; los hallazgos se muestran resumidos y, si se
    pide, se escriben en CSV (todos) y en un informe markdown.
    """

    help = "Valida la consistencia contable de los reportes procesados (solo lectura)."

    def add_arguments(self, parser):
        parser.add_argument("--empresa", help="Código BBV de la empresa (p. ej. DIN).")
        parser.add_argument(
            "--tolerancia", default=str(TOLERANCIA_CONTABLE),
            help=f"Tolerancia en miles de Bs (por defecto {TOLERANCIA_CONTABLE}).",
        )
        parser.add_argument(
            "--umbral-variacion", default=str(UMBRAL_VARIACION),
            help=f"Variación máxima en ± %% respecto del trimestre anterior (por defecto {UMBRAL_VARIACION}).",
        )
        parser.add_argument("--csv", help="Ruta del CSV con todos los hallazgos.")
        parser.add_argument("--md", help="Ruta del informe markdown.")

    def handle(self, *args, **options):
        codigo = (options.get("empresa") or "").strip().upper()
        tolerancia = _decimal_argumento(options["tolerancia"])
        umbral = _decimal_argumento(options["umbral_variacion"])
        if tolerancia < 0:
            raise CommandError("La tolerancia no puede ser negativa.")
        if umbral <= 0:
            raise CommandError("El umbral de variación debe ser mayor que cero.")

        reportes = (
            ReporteFinanciero.objects.filter(estado_procesamiento="PROCESADO")
            .select_related("empresa")
            .prefetch_related("cuentas")
            .order_by("empresa__codigo_bbv", "gestion", "trimestre")
        )
        if codigo:
            if not Empresa.objects.filter(codigo_bbv=codigo).exists():
                raise CommandError(f"No existe una empresa con código {codigo}.")
            reportes = reportes.filter(empresa__codigo_bbv=codigo)

        validables = [a_reporte_validable(r) for r in reportes]
        hallazgos = validar_serie(validables, tolerancia=tolerancia, umbral_variacion=umbral)

        self.stdout.write(f"Reportes validados: {len(validables)}")
        for (tipo, severidad), cantidad in contar_por_regla(hallazgos).items():
            self.stdout.write(f"  {tipo} [{severidad}]: {cantidad}")
        self.stdout.write(f"Total de hallazgos: {len(hallazgos)}")

        if options.get("csv"):
            escribir_csv(hallazgos, options["csv"])
            self.stdout.write(f"CSV escrito en {options['csv']}")
        if options.get("md"):
            parametros = {"tolerancia": tolerancia, "umbral_variacion": umbral, "empresa": codigo}
            escribir_markdown(hallazgos, parametros, timezone.localtime(), options["md"])
            self.stdout.write(f"Informe escrito en {options['md']}")
