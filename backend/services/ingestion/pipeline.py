from django.utils import timezone
from apps.financials.models import Empresa, ReporteFinanciero
from apps.processing.models import ProcesoCarga
from services.ingestion.bbv_downloader import BBVDownloader
from services.ingestion.pdf_parser import PDFParser
from services.ingestion.cleaners import DataCleaner
from services.ingestion.procesamiento import (
    armar_datos_json,
    guardar_reporte_en_revision,
    guardar_reporte_procesado,
    marcar_error,
    mensaje_de_revision,
    requiere_revision,
    validar_periodo,
)
from services.analytics.indicator_engine import IndicatorEngine


class EjecucionCancelada(Exception):
    """El usuario canceló la ejecución; se corta entre etapas."""


class _SinObservador:
    """Observador nulo: la ejecución síncrona de siempre (comandos, endpoint viejo)."""

    def iniciar(self, etapa):
        pass

    def terminar(self, etapa, error=None):
        pass

    def cancelado(self):
        return False


class FinancialPipeline:
    def __init__(self, usuario=None):
        self.downloader = BBVDownloader()
        self.parser = PDFParser()
        self.cleaner = DataCleaner()
        self.engine = IndicatorEngine()
        # Quién dispara la ejecución (None si viene de un comando programado).
        self.usuario = usuario if getattr(usuario, "is_authenticated", False) else None
        self.observador = _SinObservador()
        # True si el reporte se creó en esta llamada (para limpiarlo si se cancela).
        self.reporte_creado = False

    def _etapa(self, nombre):
        """Punto de control antes de cada etapa: corta si se pidió cancelar."""
        if self.observador.cancelado():
            raise EjecucionCancelada()
        self.observador.iniciar(nombre)

    def _crear_proceso(self, empresa, reporte, tipo):
        return ProcesoCarga.objects.create(
            empresa=empresa,
            reporte=reporte,
            usuario=self.usuario,
            tipo_proceso=tipo,
            estado="en_proceso"
        )

    def _actualizar_proceso(self, proceso, error=None):
        if error:
            proceso.estado = "fallido"
            proceso.mensaje_error = str(error)
        else:
            proceso.estado = "exitoso"
        proceso.fecha_fin = timezone.now()
        proceso.save()
        
    def procesar_reporte(self, empresa: Empresa, gestion: int, trimestre: int, observador=None) -> dict:
        """
        Orquesta el flujo: Descarga -> Parser -> Limpiar -> Calcular Ratios -> Guardar BD.

        `observador` (opcional) recibe el inicio y el fin de cada etapa
        (descarga, extraccion, limpieza, validacion) y puede pedir cancelar;
        en ese caso se lanza EjecucionCancelada entre etapas.
        """
        self.observador = observador or _SinObservador()
        self.reporte_creado = False
        self.reporte_actual = None
        proceso_carga_completa = self._crear_proceso(empresa, None, "carga_completa")
        obs = self.observador

        try:
            # 1: Obtener o crear el reporte base
            self._etapa("descarga")
            reporte, self.reporte_creado = ReporteFinanciero.objects.get_or_create(
                empresa=empresa,
                gestion=gestion,
                trimestre=trimestre,
                tipo_periodo="TRIMESTRAL",
                defaults={'estado_procesamiento': "PENDIENTE"}
            )
            self.reporte_actual = reporte
            proceso_carga_completa.reporte = reporte
            proceso_carga_completa.save()

            # Descarga
            proceso_desc = self._crear_proceso(empresa, reporte, "descarga")
            extra = {} if isinstance(obs, _SinObservador) else {"debe_cancelar": obs.cancelado}
            download_result = self.downloader.download_report(empresa.codigo_bbv, gestion, trimestre, **extra)
            if download_result.get('cancelado'):
                raise EjecucionCancelada()

            if not download_result['success']:
                obs.terminar("descarga", download_result.get('error'))
                self._actualizar_proceso(proceso_desc, download_result.get('error'))
                self._actualizar_proceso(proceso_carga_completa, "Falla en descarga.")
                reporte.estado_procesamiento = "ERROR"
                reporte.mensaje_error = download_result.get('error')
                reporte.save()
                return download_result

            reporte.url_pdf = download_result['url']
            reporte.ruta_archivo = download_result['ruta_archivo_local']
            reporte.nombre_archivo = download_result['nombre_archivo']
            reporte.hash_archivo = download_result['hash_archivo']
            reporte.tamano_archivo = download_result['tamano_bytes']
            reporte.fecha_descarga = timezone.now()
            reporte.estado_procesamiento = "DESCARGADO"
            # El PDF existe: un diagnóstico anterior de la falla ya no aplica.
            reporte.diagnostico_error = None
            reporte.fecha_diagnostico_error = None
            reporte.save()
            self._actualizar_proceso(proceso_desc)
            obs.terminar("descarga")

            # 2: Extracción y validación del periodo del encabezado
            self._etapa("extraccion")
            proceso_extr = self._crear_proceso(empresa, reporte, "extraccion")
            parse_result = self.parser.parse(reporte.ruta_archivo)

            if not parse_result['success']:
                obs.terminar("extraccion", parse_result.get('error'))
                self._actualizar_proceso(proceso_extr, parse_result.get('error'))
                self._actualizar_proceso(proceso_carga_completa, "Falla extracción.")
                marcar_error(reporte, parse_result.get('error'))
                return parse_result

            rechazo = validar_periodo(parse_result, gestion, trimestre)
            if rechazo:
                obs.terminar("extraccion", rechazo)
                self._actualizar_proceso(proceso_extr, rechazo)
                self._actualizar_proceso(proceso_carga_completa, "PDF de otro periodo.")
                marcar_error(reporte, rechazo)
                return {'success': False, 'error': rechazo, 'rechazado_por_fecha': True}

            self._actualizar_proceso(proceso_extr)
            obs.terminar("extraccion")

            # 3: Limpieza
            self._etapa("limpieza")
            proceso_limp = self._crear_proceso(empresa, reporte, "limpieza")
            clean_result = self.cleaner.clean(parse_result['valores_brutos'], cuentas=parse_result['cuentas'])
            if not clean_result['success']:
                obs.terminar("limpieza", clean_result.get('error'))
                self._actualizar_proceso(proceso_limp, clean_result.get('error'))
                self._actualizar_proceso(proceso_carga_completa, "Falla limpieza.")
                marcar_error(reporte, clean_result.get('error'), datos_json=armar_datos_json(parse_result))
                return clean_result

            obs.terminar("limpieza")

            # 4: Validación contable (ecuación, signos) y cálculo de indicadores
            self._etapa("validacion")
            if requiere_revision(clean_result):
                # Pasivo negativo o balance descuadrado: se guardan los valores
                # originales del PDF, sin indicadores, para revisión manual.
                motivo = mensaje_de_revision(clean_result)
                obs.terminar("validacion", motivo)
                self._actualizar_proceso(proceso_limp, motivo)
                self._actualizar_proceso(proceso_carga_completa, "Reporte en revisión.")
                guardar_reporte_en_revision(reporte, parse_result, clean_result)
                return {
                    'success': False,
                    'en_revision': True,
                    'report_id': reporte.id_reporte,
                    'error': motivo,
                }

            self._actualizar_proceso(proceso_limp)

            # Cálculo de Indicadores
            proceso_calc = self._crear_proceso(empresa, reporte, "calculo")
            calc_result = self.engine.calculate(clean_result['valores_limpios'])
            self._actualizar_proceso(proceso_calc)

            # 5: Guardar en Base de Datos (totales, unidad, cuentas e indicadores)
            guardar_reporte_procesado(reporte, parse_result, clean_result, calc_result)
            obs.terminar("validacion")

            self._actualizar_proceso(proceso_carga_completa)
            return {
                'success': True, 
                'report_id': reporte.id_reporte,
                'patron_exitoso': reporte.nombre_archivo
            }
            
        except EjecucionCancelada:
            proceso_carga_completa.estado = "cancelado"
            proceso_carga_completa.mensaje_error = "Cancelado por el usuario."
            proceso_carga_completa.fecha_fin = timezone.now()
            proceso_carga_completa.save()
            raise
        except Exception as e:
            self._actualizar_proceso(proceso_carga_completa, str(e))
            return {'success': False, 'error': f"Error en pipeline central: {str(e)}"}
