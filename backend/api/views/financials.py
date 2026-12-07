from rest_framework.viewsets import ModelViewSet
from rest_framework.permissions import IsAuthenticated
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.financials.models import (
    Empresa,
    SectorEmpresa,
    ReporteFinanciero
)

from api.serializers.financials import (
    EmpresaSerializer,
    SectorEmpresaSerializer,
    ReporteFinancieroSerializer
)

from core.permissions import PermisoDatosFinancieros
from services.ingestion.pipeline import FinancialPipeline

# Matriz de permisos (core/permissions.py): leer, cualquier autenticado;
# crear, editar, cambiar estado y disparar el pipeline, Administrador y
# Analista; borrar, solo Administrador.
PERMISOS_DATOS_FINANCIEROS = [IsAuthenticated, PermisoDatosFinancieros]


class SectorEmpresaViewSet(ModelViewSet):
    queryset = SectorEmpresa.objects.all()
    serializer_class = SectorEmpresaSerializer
    permission_classes = PERMISOS_DATOS_FINANCIEROS


class EmpresaViewSet(ModelViewSet):
    queryset = Empresa.objects.all()
    serializer_class = EmpresaSerializer
    permission_classes = PERMISOS_DATOS_FINANCIEROS
    filterset_fields = ['sector']
    search_fields = ['nombre', 'codigo_bbv', 'sigla']
    ordering_fields = ['nombre', 'codigo_bbv', 'created_at']

    # POST: Administrador y Analista (descarga y procesamiento del pipeline).
    @action(
        detail=True,
        methods=["post"],
        url_path="actualizar-reportes"
    )
    def actualizar_reportes(self, request, pk=None):
        empresa = self.get_object()

        gestion = request.data.get("gestion")
        trimestre = request.data.get("trimestre")

        if not gestion or not trimestre:
            return Response(
                {
                    "error": "Debe proporcionar gestion y trimestre"
                },
                status=400
            )

        try:
            pipeline = FinancialPipeline()

            resultado = pipeline.procesar_reporte(
                empresa,
                int(gestion),
                int(trimestre)
            )

            if resultado.get("success"):
                return Response(
                    {
                        "status": "Pipeline ejecutado correctamente",
                        "data": resultado
                    }
                )

            return Response(
                {
                    "status": "Error durante la ejecución",
                    "error": resultado.get("error")
                },
                status=500
            )

        except Exception as e:
            return Response(
                {
                    "status": "Error inesperado",
                    "error": str(e)
                },
                status=500
            )


class ReporteFinancieroViewSet(ModelViewSet):
    queryset = ReporteFinanciero.objects.all().order_by('-created_at')
    serializer_class = ReporteFinancieroSerializer
    permission_classes = PERMISOS_DATOS_FINANCIEROS
    filterset_fields = ['empresa', 'gestion', 'trimestre', 'estado_procesamiento']
    ordering_fields = ['gestion', 'trimestre', 'created_at']