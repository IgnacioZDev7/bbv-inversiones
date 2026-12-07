import pytest
from decimal import Decimal
from apps.financials.models import Empresa, SectorEmpresa, ReporteFinanciero
from apps.analytics.services import AnalysisEngine, RecommendationService, calculate_financial_health_score
from apps.analytics.models import IndicadorFinanciero, ValorIndicador

@pytest.fixture
def base_data(db):
    sector = SectorEmpresa.objects.create(nombre="Tecnología")
    empresa = Empresa.objects.create(nombre="Test Corp", codigo_bbv="TEST", sector=sector)
    reporte = ReporteFinanciero.objects.create(
        empresa=empresa,
        gestion=2024,
        tipo_periodo="ANUAL",
        estado_procesamiento="PROCESADO",
        datos_extraidos_json={
            "total_activo": 1000000,
            "total_pasivo": 400000,
            "total_patrimonio": 600000,
            "total_activo_corriente": 200000,
            "total_pasivo_corriente": 100000,
        }
    )
    return empresa, reporte

@pytest.mark.django_db
class TestAnalysisEngine:
    
    def test_calculate_ratios(self, base_data):
        empresa, reporte = base_data
        engine = AnalysisEngine()
        indicador = engine.process_report(reporte.id_reporte)
        
        assert indicador is not None
        assert indicador.reporte == reporte
        
        # Verificar Liquidez Corriente (200k / 100k = 2.0)
        liq = ValorIndicador.objects.get(indicador=indicador, catalogo_indicador__codigo="LIQUIDEZ_CORRIENTE")
        assert liq.valor == Decimal("2.0")

        # Verificar Endeudamiento (400k / 1M = 0.4)
        end = ValorIndicador.objects.get(indicador=indicador, catalogo_indicador__codigo="ENDEUDAMIENTO")
        assert end.valor == Decimal("0.4")

        # Los totales del balance se conservan como indicadores TOTAL_*
        total = ValorIndicador.objects.get(indicador=indicador, catalogo_indicador__codigo="TOTAL_ACTIVO")
        assert total.valor == Decimal("1000000")

    def test_score_logic(self, base_data):
        empresa, reporte = base_data
        engine = AnalysisEngine()
        indicador = engine.process_report(reporte.id_reporte)
        
        # Con liq=2.0, end=0.4, solv=2.5, score >= 60 (Saludable)
        score = calculate_financial_health_score(liquidez=2.0, endeudamiento=0.4, crecimiento_patrimonial=0, solvencia=2.5)
        assert score >= 60
        assert indicador.score_financiero >= 60

@pytest.mark.django_db
class TestRecommendationService:
    
    def test_get_top_recommendations(self, base_data):
        empresa, reporte = base_data
        # Procesar indicadores
        AnalysisEngine().process_report(reporte.id_reporte)
        
        service = RecommendationService()
        recoms = service.get_top_recommendations()
        
        assert len(recoms) > 0
        assert recoms[0]["empresa_id"] == empresa.id_empresa
        assert "recomendacion" in recoms[0]
