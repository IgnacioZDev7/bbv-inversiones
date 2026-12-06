import logging

from django.db import DatabaseError, connection
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

logger = logging.getLogger(__name__)


class SaludView(APIView):
    """Chequeo de salud para el proveedor de despliegue.

    Público y sin límite de peticiones. Verifica la conexión a la base de
    datos con una consulta trivial; si falla responde 503.
    """
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = []

    def get(self, request):
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                cursor.fetchone()
        except DatabaseError:
            logger.exception("Chequeo de salud: la base de datos no responde.")
            return Response(
                {"estado": "error", "detalle": "Base de datos no disponible."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        return Response({"estado": "ok"})
