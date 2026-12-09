from rest_framework import viewsets
from rest_framework.views import APIView
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from apps.analytics.models import (
    IndicadorFinanciero,
    RecomendacionIA
)
from apps.analytics.services import (
    AnalysisEngine,
    RecommendationService,
    metodologia_salud,
)
from api.serializers.analytics import (
    IndicadorFinancieroSerializer,
    RecomendacionSerializer
)
from apps.financials.models import ReporteFinanciero
from apps.audit.registro import registrar_consulta
from core.permissions import CanManageData

class IndicadorViewSet(viewsets.ReadOnlyModelViewSet):
    """
    ViewSet para consultar indicadores financieros calculados.
    """
    queryset = IndicadorFinanciero.objects.all().order_by('-reporte__gestion', '-reporte__trimestre')
    serializer_class = IndicadorFinancieroSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        queryset = super().get_queryset()
        empresa_id = self.request.query_params.get('empresa')
        if empresa_id:
            queryset = queryset.filter(reporte__empresa_id=empresa_id)
        return queryset

    @action(detail=False, methods=['get'])
    def resumen(self, request):
        """
        Retorna el indicador más reciente de una empresa.
        """
        empresa_id = request.query_params.get('empresa')
        if not empresa_id:
            return Response({"error": "Debe proporcionar el ID de la empresa"}, status=400)
        
        latest = self.get_queryset().filter(reporte__empresa_id=empresa_id).first()
        if not latest:
            return Response({"mensaje": "No hay indicadores para esta empresa"}, status=404)
        
        serializer = self.get_serializer(latest)
        registrar_consulta(request, IndicadorFinanciero._meta.db_table, empresa_id, "indicadores",
                           f"Consulta del resumen de indicadores de la empresa {empresa_id}.")
        return Response(serializer.data)

    @action(detail=False, methods=['get'])
    def historico(self, request):
        """
        Retorna la serie histórica de indicadores para gráficos.
        """
        empresa_id = request.query_params.get('empresa')
        if not empresa_id:
            return Response({"error": "Debe proporcionar el ID de la empresa"}, status=400)
        
        queryset = self.get_queryset().filter(reporte__empresa_id=empresa_id).order_by('reporte__gestion', 'reporte__trimestre')
        serializer = self.get_serializer(queryset, many=True)
        registrar_consulta(request, IndicadorFinanciero._meta.db_table, empresa_id, "indicadores",
                           f"Consulta del histórico de indicadores de la empresa {empresa_id}.")
        return Response(serializer.data)

    # Recalcular es una operación del pipeline: Administrador y Analista.
    @action(detail=False, methods=['post'], permission_classes=[IsAuthenticated, CanManageData])
    def recalcular(self, request):
        """
        Fuerza el recalculo de indicadores para todos los reportes de una empresa.
        """
        empresa_id = request.query_params.get('empresa')
        if not empresa_id:
            return Response({"error": "Debe proporcionar el ID de la empresa"}, status=400)
        
        reportes = ReporteFinanciero.objects.filter(empresa_id=empresa_id, estado_procesamiento='PROCESADO')
        engine = AnalysisEngine()
        
        resultados = []
        for reporte in reportes:
            ind = engine.process_report(reporte.id_reporte)
            if ind:
                resultados.append(ind.id_indicador)
        
        return Response({
            "mensaje": f"Se recalcularon {len(resultados)} reportes para la empresa {empresa_id}",
            "indicadores_ids": resultados
        })


class RecomendacionViewSet(viewsets.ReadOnlyModelViewSet):
    """
    ViewSet para obtener recomendaciones de inversión basadas en IA.
    """
    queryset = RecomendacionIA.objects.all()
    serializer_class = RecomendacionSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        # Cada usuario solo ve sus propias recomendaciones (ajenas -> 404).
        return self.queryset.filter(usuario=self.request.user).order_by('-created_at')

    @action(detail=False, methods=['get'])
    def top(self, request):
        """
        Retorna el ranking de empresas recomendadas.
        """
        service = RecommendationService()
        data = service.get_top_recommendations()
        return Response(data)


class PerfilesInversionView(APIView):
    """Perfiles de inversión por empresa (análisis informativo, no recomendación)."""

    permission_classes = [IsAuthenticated]

    def get(self, request, format=None):
        from apps.analytics.perfiles import perfiles_inversion

        return Response(perfiles_inversion())


class MetodologiaSaludView(APIView):
    """Pesos y umbrales del puntaje de salud financiera (para explicarlo en la UI)."""

    permission_classes = [IsAuthenticated]

    def get(self, request, format=None):
        return Response(metodologia_salud())
