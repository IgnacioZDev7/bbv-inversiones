"""Resumen de la página Pipeline (Administrador y Analista)."""
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from core.permissions import CanManageData
from services.ingestion.resumen_pipeline import resumen_pipeline


class ResumenPipelineView(APIView):
    permission_classes = [IsAuthenticated, CanManageData]

    def get(self, request, format=None):
        return Response(resumen_pipeline())
