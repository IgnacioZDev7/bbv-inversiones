from django.core.management.base import BaseCommand
from apps.audit.contexto import ORIGEN_PIPELINE, contexto_auditoria
from apps.audit.models import BitacoraSistema
from apps.audit.registro import registrar_evento
from apps.financials.models import Empresa, ReporteFinanciero
from services.ingestion.pipeline import FinancialPipeline
from django.utils import timezone

class Command(BaseCommand):
    help = 'Ejecuta el pipeline de actualización financiera para todas las empresas activas'

    def add_arguments(self, parser):
        parser.add_argument('--gestion', type=int, help='Año de la gestión (ej. 2023)')
        parser.add_argument('--trimestre', type=int, help='Trimestre (1-4)')

    def handle(self, *args, **options):
        gestion = options.get('gestion') or timezone.now().year
        trimestre = options.get('trimestre')

        # Determinar trimestre automáticamente si no se provee
        if not trimestre:
            mes = timezone.now().month
            if mes <= 3: trimestre = 1
            elif mes <= 6: trimestre = 2
            elif mes <= 9: trimestre = 3
            else: trimestre = 4

        self.stdout.write(self.style.NOTICE(f'Iniciando pipeline para Gestión {gestion}, Trimestre {trimestre}...'))

        # Los cambios de los reportes quedan en la bitácora con origen pipeline.
        # Las tablas derivadas (cuentas, indicadores) no se auditan fila a fila:
        # la ejecución completa se registra como un único evento resumen.
        # Si el pipeline se interrumpe por una excepción, el evento se registra
        # igual (estado "error") y la excepción se vuelve a lanzar.
        with contexto_auditoria(origen=ORIGEN_PIPELINE):
            try:
                exitos, fallos = self._procesar_empresas(gestion, trimestre)
            except Exception as error:
                registrar_evento(
                    BitacoraSistema.Accion.PROCESO,
                    ReporteFinanciero._meta.db_table,
                    descripcion=(f'Pipeline de reportes {gestion}-T{trimestre} interrumpido por un error: '
                                 f'{type(error).__name__}: {error}'),
                    nuevo={'gestion': gestion, 'trimestre': trimestre, 'estado': 'error',
                           'error': type(error).__name__},
                )
                raise
            registrar_evento(
                BitacoraSistema.Accion.PROCESO,
                ReporteFinanciero._meta.db_table,
                descripcion=f'Pipeline de reportes {gestion}-T{trimestre}: {exitos} exitosos, {fallos} fallidos.',
                nuevo={'gestion': gestion, 'trimestre': trimestre, 'estado': 'completado',
                       'exitos': exitos, 'fallos': fallos},
            )

        self.stdout.write(self.style.MIGRATE_HEADING(
            f'\nResumen: {exitos} exitosos, {fallos} fallidos.'
        ))

    def _procesar_empresas(self, gestion, trimestre):
        empresas = Empresa.objects.filter(activa=True)
        pipeline = FinancialPipeline()

        exitos = 0
        fallos = 0

        for empresa in empresas:
            self.stdout.write(f'Procesando {empresa.nombre} ({empresa.codigo_bbv})...')
            result = pipeline.procesar_reporte(empresa, gestion, trimestre)

            if result['success']:
                self.stdout.write(self.style.SUCCESS(f'  Éxito: {empresa.nombre}'))
                exitos += 1
            else:
                self.stdout.write(self.style.ERROR(f'  Fallo: {empresa.nombre}. Motivo: {result.get("error")}'))
                fallos += 1

        return exitos, fallos
