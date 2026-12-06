"""Admin-only endpoints to trigger, list and download database backups."""
from django.http import FileResponse
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.services import (
    BackupFileError,
    BackupPathError,
    create_backup,
    list_backups,
    resolve_backup_path,
)
from core.permissions import IsAdministrador


class BackupListCreateView(APIView):
    """GET lists the stored backups; POST triggers a new one."""

    permission_classes = [IsAuthenticated, IsAdministrador]

    def get(self, request, format=None):
        return Response(list_backups())

    def post(self, request, format=None):
        try:
            resultado = create_backup()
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

        return FileResponse(
            ruta.open("rb"),
            as_attachment=True,
            filename=ruta.name,
            content_type="application/json",
        )
