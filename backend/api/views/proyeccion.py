"""Endpoints de la proyección financiera.

Lectura (cualquier usuario autenticado): sirven el JSON precalculado de la
versión ACTIVA del modelo, sin torch. Reentrenamiento (solo Administrador):
lanza la retadora en segundo plano y devuelve la ejecución para consultarla.
"""
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from api.serializers.proyeccion import VersionModeloProyeccionSerializer
from apps.analytics import proyeccion as servicio
from apps.analytics.models import VersionModeloProyeccion
from apps.audit.registro import registrar_consulta
from apps.financials.models import Empresa, SectorEmpresa
from core.permissions import IsAdministrador

SIN_VERSION_ACTIVA = "No hay una versión activa del modelo de proyección."


def _error(mensaje, codigo=status.HTTP_404_NOT_FOUND):
    return Response({"error": mensaje}, status=codigo)


class _VistaVersionActiva(APIView):
    permission_classes = [IsAuthenticated]

    def _empresa(self, codigo):
        return Empresa.objects.select_related("sector").filter(codigo_bbv=codigo.upper()).first()


class ProyeccionEmpresaView(_VistaVersionActiva):
    """Historia real + proyección a 4 trimestres con bandas de una empresa."""

    def get(self, request, codigo, format=None):
        version = servicio.version_activa()
        if version is None:
            return _error(SIN_VERSION_ACTIVA)
        empresa = self._empresa(codigo)
        if empresa is None:
            return _error(f"No existe la empresa {codigo.upper()}.")
        respuesta = servicio.respuesta_empresa(version, empresa)
        if respuesta is None:
            return _error(f"La empresa {empresa.codigo_bbv} no forma parte del modelo de proyección activo.")
        registrar_consulta(request, Empresa._meta.db_table, empresa.pk, "proyeccion",
                           f"Consulta de la proyección de la empresa {empresa.codigo_bbv}.")
        return Response(respuesta)


class ProyeccionSectorView(_VistaVersionActiva):
    """Variación proyectada (%) h=1..4 por variable de las empresas de un sector."""

    def get(self, request, id_sector, format=None):
        version = servicio.version_activa()
        if version is None:
            return _error(SIN_VERSION_ACTIVA)
        sector = SectorEmpresa.objects.filter(pk=id_sector).first()
        if sector is None:
            return _error(f"No existe el sector {id_sector}.")
        respuesta = servicio.respuesta_sector(version, sector)
        registrar_consulta(request, SectorEmpresa._meta.db_table, sector.pk, "proyeccion",
                           f"Consulta de la proyección del sector {sector.nombre}.")
        return Response(respuesta)


class ValidacionProyeccionView(_VistaVersionActiva):
    """Panel de validación (predicho vs. real): métricas agregadas y empresas."""

    def get(self, request, format=None):
        version = servicio.version_activa()
        if version is None:
            return _error(SIN_VERSION_ACTIVA)
        return Response(servicio.respuesta_validacion(version))


class ValidacionProyeccionEmpresaView(_VistaVersionActiva):
    """Panel de validación de una empresa: series por variable y horizonte."""

    def get(self, request, codigo, format=None):
        version = servicio.version_activa()
        if version is None:
            return _error(SIN_VERSION_ACTIVA)
        empresa = self._empresa(codigo)
        if empresa is None:
            return _error(f"No existe la empresa {codigo.upper()}.")
        respuesta = servicio.respuesta_validacion_empresa(version, empresa)
        if respuesta is None:
            return _error(f"La empresa {empresa.codigo_bbv} no está en el panel de validación.")
        return Response(respuesta)


class VersionesProyeccionView(APIView):
    """Historial de versiones del modelo (fecha, métricas, estado, quién la activó)."""

    permission_classes = [IsAuthenticated]

    def get(self, request, format=None):
        versiones = (
            VersionModeloProyeccion.objects
            .select_related("entrenada_por", "activada_por")
            .defer("pesos", "proyecciones", "validacion", "bandas", "escalador", "config")
        )
        return Response(VersionModeloProyeccionSerializer(versiones, many=True).data)


class ReentrenarProyeccionView(APIView):
    """Lanza el reentrenamiento campeona/retadora en segundo plano."""

    permission_classes = [IsAuthenticated, IsAdministrador]
    throttle_scope = "proyeccion_reentrenar"

    def post(self, request, format=None):
        if not servicio.torch_disponible():
            return _error(servicio.MENSAJE_SIN_TORCH, status.HTTP_503_SERVICE_UNAVAILABLE)
        try:
            ejecucion = servicio.iniciar_reentrenamiento(request.user)
        except servicio.ReentrenamientoEnCurso as exc:
            return _error(str(exc), status.HTTP_409_CONFLICT)
        except servicio.ReentrenamientoNoIniciado as exc:
            return _error(str(exc), status.HTTP_500_INTERNAL_SERVER_ERROR)
        return Response(
            {
                "id_ejecucion": ejecucion.pk,
                "estado": ejecucion.estado,
                "mensaje": "Reentrenamiento iniciado. Consultar su estado con el id de ejecución.",
            },
            status=status.HTTP_202_ACCEPTED,
        )


class EstadoReentrenamientoView(APIView):
    """Estado de una ejecución de reentrenamiento."""

    permission_classes = [IsAuthenticated, IsAdministrador]

    def get(self, request, id_ejecucion, format=None):
        ejecucion = servicio.ejecucion_de_reentrenamiento(id_ejecucion)
        if ejecucion is None:
            return _error(f"No existe la ejecución de reentrenamiento {id_ejecucion}.")
        return Response({
            "id_ejecucion": ejecucion.pk,
            "estado": ejecucion.estado,
            "fecha_inicio": ejecucion.fecha_inicio,
            "fecha_fin": ejecucion.fecha_fin,
            "resultado": servicio.resultado_ejecucion(ejecucion),
        })
