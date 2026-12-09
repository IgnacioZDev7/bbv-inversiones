"""Campana de la cabecera: eventos relevantes para el rol del usuario."""
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.notificaciones import notificaciones_para


class NotificacionesView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, format=None):
        return Response({"notificaciones": notificaciones_para(request.user)})
