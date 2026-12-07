from decimal import Decimal
from apps.analytics.models import CatalogoIndicador, IndicadorFinanciero
from apps.financials.models import ReporteFinanciero
from django.db import transaction
from services.analytics.codigos_indicadores import CATALOGO_INDICADORES
from services.analytics.indicator_engine import IndicatorEngine
from services.analytics.persistencia_indicadores import guardar_indicadores
from services.ingestion.cleaners import CAMPOS_TOTALES


def calculate_financial_health_score(liquidez, endeudamiento, crecimiento_patrimonial, solvencia=None):
    """
    Función centralizada de puntaje de salud financiera.
    Fórmula: 35% liquidez + 35% endeudamiento + 20% crecimiento patrimonial + 10% solvencia
    Clasificación: >=80 Excelente, >=60 Saludable, >=40 Observación, <40 Riesgo
    """
    liq_score = min(35, max(0, (liquidez - 0.8) / 0.7 * 35)) if liquidez is not None else 0
    end_score = min(35, max(0, (0.9 - endeudamiento) / 0.5 * 35)) if endeudamiento is not None else 0
    trend_score = min(20, max(0, (crecimiento_patrimonial + 0.15) / 0.25 * 20)) if crecimiento_patrimonial is not None else 0
    solv_score = min(10, max(0, (solvencia - 1.0) / 1.0 * 10)) if solvencia is not None else 0
    total = min(100, max(0, liq_score + end_score + trend_score + solv_score))
    return round(total)


def classify_health_score(score):
    if score >= 80:
        return "Excelente"
    if score >= 60:
        return "Saludable"
    if score >= 40:
        return "Observación"
    return "Riesgo"


class AnalysisEngine:
    """
    Motor de análisis financiero encargado de calcular y persistir indicadores.
    """

    def initialize_catalog(self):
        """
        Asegura que el catálogo de indicadores esté poblado con los códigos
        unificados (services.analytics.codigos_indicadores).
        """
        for codigo, definicion in CATALOGO_INDICADORES.items():
            CatalogoIndicador.objects.get_or_create(
                codigo=codigo,
                defaults={"nombre": definicion["nombre"], "formula": definicion["formula"]},
            )

    @transaction.atomic
    def process_report(self, reporte_id: int):
        """
        Recalcula los indicadores de un reporte a partir de sus totales.

        No borra nada de lo que guardó el pipeline (TOTAL_*, cuentas): solo
        inserta o actualiza valores con los mismos códigos que el pipeline.
        """
        reporte = ReporteFinanciero.objects.get(pk=reporte_id)
        if reporte.estado_procesamiento != "PROCESADO" or not reporte.datos_extraidos_json:
            return None

        # 1. Totales del balance general guardados por el pipeline
        d = reporte.datos_extraidos_json
        totales = {campo: d.get(campo) for campo in CAMPOS_TOTALES}

        # 2. Cálculos (mismo motor que el pipeline) y persistencia sin borrado
        indicadores = IndicatorEngine().calculate(totales)["indicators"]
        indicador_base = guardar_indicadores(reporte, totales, indicadores)

        # 3. Calcular score financiero global centralizado
        activo = float(d.get("total_activo") or 0)
        pasivo = float(d.get("total_pasivo") or 0)
        score = calculate_financial_health_score(
            liquidez=float(indicadores.get("liquidez_corriente", 0)),
            endeudamiento=float(indicadores.get("endeudamiento", 0)),
            crecimiento_patrimonial=0,
            solvencia=activo / pasivo if pasivo > 0 else 0
        )
        indicador_base.score_financiero = Decimal(score)
        indicador_base.save()

        return indicador_base


class RecommendationService:
    """
    Genera recomendaciones de inversión basadas en el score de salud financiera.
    """

    def get_top_recommendations(self):
        from apps.financials.models import Empresa
        
        empresas = Empresa.objects.filter(activa=True)
        recomendaciones = []

        for empresa in empresas:
            # Obtener el indicador más reciente
            latest_indicator = IndicadorFinanciero.objects.filter(
                reporte__empresa=empresa
            ).order_by('-reporte__gestion', '-reporte__trimestre').first()

            if not latest_indicator:
                continue

            score = float(latest_indicator.score_financiero)
            
            clasificacion_salud = classify_health_score(score)
            
            if score >= 80:
                tag = "RECOMENDADA"
                justificacion = f"Salud financiera {clasificacion_salud}. Sólida solvencia patrimonial y alta liquidez corriente."
            elif score >= 60:
                tag = "RECOMENDADA"
                justificacion = f"Salud financiera {clasificacion_salud}. Niveles de deuda moderados y liquidez adecuada."
            elif score >= 40:
                tag = "OBSERVAR"
                justificacion = f"Salud financiera en {clasificacion_salud}. Algunos indicadores requieren monitoreo."
            else:
                tag = "RIESGO ALTO"
                justificacion = f"Salud financiera en {clasificacion_salud}. Indicadores por debajo del promedio sectorial."

            recomendaciones.append({
                "empresa_id": empresa.id_empresa,
                "nombre": empresa.nombre,
                "codigo_bbv": empresa.codigo_bbv,
                "score": score,
                "recomendacion": tag,
                "justificacion": justificacion
            })

        # Ordenar por score descendente
        return sorted(recomendaciones, key=lambda x: x['score'], reverse=True)
