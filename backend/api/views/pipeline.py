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


# ──────────────────────────────────────────────────────────────
# Ejecuciones en segundo plano (services/ingestion/ejecuciones.py)
# ──────────────────────────────────────────────────────────────
from django.shortcuts import get_object_or_404  # noqa: E402
from django.utils import timezone  # noqa: E402
from rest_framework import status  # noqa: E402

from apps.financials.models import Empresa  # noqa: E402
from apps.processing.models import EjecucionPipeline  # noqa: E402
from services.ingestion import ejecuciones  # noqa: E402


def _entero(valor, nombre):
    try:
        return int(valor)
    except (TypeError, ValueError):
        raise ValueError(f"El parámetro '{nombre}' debe ser un número entero.")


class PeriodosPipelineView(APIView):
    """GET ?empresa=<id>&desde=<año>&hasta=<año>: grilla de trimestres con su estado."""

    permission_classes = [IsAuthenticated, CanManageData]

    def get(self, request, format=None):
        try:
            empresa = get_object_or_404(Empresa, pk=_entero(request.query_params.get("empresa"), "empresa"))
            anio = timezone.localdate().year
            hasta = _entero(request.query_params.get("hasta", anio), "hasta")
            desde = _entero(request.query_params.get("desde", hasta - 4), "desde")
        except ValueError as error:
            return Response({"error": str(error)}, status=status.HTTP_400_BAD_REQUEST)
        if desde > hasta or hasta - desde > 30:
            return Response({"error": "Rango de años inválido (máximo 30 años)."}, status=status.HTTP_400_BAD_REQUEST)
        return Response({
            "plazo_publicacion_dias": ejecuciones.PLAZO_PUBLICACION_DIAS,
            "periodos": ejecuciones.grilla_periodos(empresa, desde, hasta),
        })


class EjecucionesPipelineView(APIView):
    """POST: inicia una ejecución en segundo plano. GET: las últimas (opcional ?empresa=)."""

    permission_classes = [IsAuthenticated, CanManageData]

    def get(self, request, format=None):
        qs = EjecucionPipeline.objects.select_related("empresa", "usuario")
        if request.query_params.get("empresa"):
            qs = qs.filter(empresa_id=request.query_params["empresa"])
        return Response([ejecuciones.serializar(e) for e in qs[:20]])

    def post(self, request, format=None):
        try:
            empresa = get_object_or_404(Empresa, pk=_entero(request.data.get("empresa"), "empresa"))
        except ValueError as error:
            return Response({"error": str(error)}, status=status.HTTP_400_BAD_REQUEST)
        periodos = request.data.get("periodos")
        if not isinstance(periodos, list) or not periodos:
            return Response({"error": "Indique al menos un periodo."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            ejecucion, omitidos = ejecuciones.iniciar_ejecucion(
                empresa, periodos, usuario=request.user,
                aprobar_automatico=bool(request.data.get("aprobar_automatico", True)),
            )
        except ejecuciones.PeriodosInvalidos as error:
            return Response({"error": str(error)}, status=status.HTTP_400_BAD_REQUEST)
        except ejecuciones.EjecucionEnCurso as error:
            return Response({"error": str(error)}, status=status.HTTP_409_CONFLICT)
        return Response({**ejecuciones.serializar(ejecucion), "omitidos": omitidos}, status=status.HTTP_201_CREATED)


class EjecucionPipelineDetalleView(APIView):
    permission_classes = [IsAuthenticated, CanManageData]

    def get(self, request, id_ejecucion, format=None):
        ejecucion = get_object_or_404(EjecucionPipeline.objects.select_related("empresa", "usuario"), pk=id_ejecucion)
        return Response(ejecuciones.serializar(ejecuciones.consultar(ejecucion)))


class CancelarEjecucionPipelineView(APIView):
    """POST: cancela al instante; el hilo se detiene en su siguiente punto de control."""

    permission_classes = [IsAuthenticated, CanManageData]

    def post(self, request, id_ejecucion, format=None):
        ejecucion = get_object_or_404(EjecucionPipeline.objects.select_related("empresa", "usuario"), pk=id_ejecucion)
        ejecuciones.cancelar_ejecucion(ejecucion)
        ejecucion.refresh_from_db()
        return Response(ejecuciones.serializar(ejecucion))
