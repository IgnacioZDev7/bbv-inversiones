"""Respaldos de la base de datos (solo Administrador): generar (completo o
parcial por módulos), listar el historial, descargar y restaurar con doble
confirmación. Cada operación queda en la bitácora de auditoría."""
import logging

from django.http import FileResponse
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.registro import registrar_evento
from apps.audit.services import (
    MODULOS_RESPALDO,
    BackupFileError,
    BackupPathError,
    ConfirmacionRestauracionError,
    RespaldoInvalidoError,
    create_backup,
    detalle_respaldo,
    list_backups,
    resolve_backup_path,
    restaurar_respaldo,
    validar_modulos,
)
from core.permissions import IsAdministrador

logger = logging.getLogger(__name__)


class BackupListCreateView(APIView):
    """GET: historial de respaldos. POST {tipo: completo|parcial, modulos: [...]}: genera uno."""

    permission_classes = [IsAuthenticated, IsAdministrador]

    def get(self, request, format=None):
        return Response(list_backups())

    def post(self, request, format=None):
        try:
            tipo, modulos = validar_modulos(request.data.get("tipo"), request.data.get("modulos"))
        except RespaldoInvalidoError as exc:
            return Response({"error": str(exc), "modulos_disponibles": list(MODULOS_RESPALDO)},
                            status=status.HTTP_400_BAD_REQUEST)

        try:
            resultado = create_backup(tipo=tipo, modulos=modulos, usuario=request.user)
        except Exception as exc:
            return Response(
                {"error": f"No se pudo generar el respaldo: {exc}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        return Response(
            {
                "mensaje": "Respaldo generado correctamente.",
                "nombre": resultado["nombre"],
                "tamano_bytes": resultado["tamano_bytes"],
                "id_ejecucion": resultado["id_ejecucion"],
                "tipo": resultado["tipo"],
                "modulos": resultado["modulos"],
                "tablas": resultado["tablas"],
            },
            status=status.HTTP_201_CREATED,
        )


class BackupDownloadView(APIView):
    """Serve one backup file, refusing anything resolved outside scripts/backups/."""

    permission_classes = [IsAuthenticated, IsAdministrador]

    def get(self, request, nombre, format=None):
        try:
            ruta = resolve_backup_path(nombre)
        except BackupPathError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except BackupFileError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_404_NOT_FOUND)

        registrar_evento(
            "RESPALDO_DESCARGADO", "respaldo", ruta.name,
            nuevo={"tamano_bytes": ruta.stat().st_size},
            descripcion=f"Descarga del respaldo {ruta.name}.",
            usuario=request.user, peticion=request,
        )
        return FileResponse(
            ruta.open("rb"),
            as_attachment=True,
            filename=ruta.name,
            content_type="application/json",
        )


class BackupRestoreView(APIView):
    """POST {confirmacion: "<nombre del archivo>"}: restaura el respaldo.

    Antes de restaurar genera un respaldo completo de seguridad y devuelve su
    nombre. La bitácora de auditoría no se restaura (es inmutable).
    """

    permission_classes = [IsAuthenticated, IsAdministrador]

    def post(self, request, nombre, format=None):
        try:
            resultado = restaurar_respaldo(nombre, request.data.get("confirmacion"), usuario=request.user)
        except BackupPathError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except BackupFileError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_404_NOT_FOUND)
        except ConfirmacionRestauracionError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception:
            logger.exception("Fallo al restaurar el respaldo %s", nombre)
            return Response(
                {"error": "No se pudo restaurar el respaldo. Revise el registro del servidor."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        return Response({"mensaje": "Respaldo restaurado correctamente.", **resultado})


class BackupDetailView(APIView):
    """GET: detalle de un respaldo (módulos y registros por tabla)."""

    permission_classes = [IsAuthenticated, IsAdministrador]

    def get(self, request, nombre, format=None):
        try:
            return Response(detalle_respaldo(nombre))
        except BackupPathError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except BackupFileError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_404_NOT_FOUND)
