"""
Vista del Asistente GEDECON.

POST /api/chat/ → respuesta con datos reales de la base (plantilla
determinística) o redactada por Ollama si está configurado. Ver
services/ai/asistente.py.
"""

import logging
import uuid

from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from api.serializers.chat import ChatRequestSerializer, ChatResponseSerializer
from services.ai.asistente import responder

logger = logging.getLogger(__name__)


@extend_schema_view(
    post=extend_schema(
        summary="Enviar mensaje al Asistente GEDECON",
        description=(
            "Responde sobre empresas y sectores de la BBV con los datos cargados en el sistema: "
            "último trimestre, indicadores, puntaje, variación trimestral y proyección orientativa. "
            "Nunca inventa cifras. El campo `fuente` indica si la respuesta salió de la plantilla "
            "o de Ollama."
        ),
        request=ChatRequestSerializer,
        responses={200: ChatResponseSerializer, 400: None, 429: None},
    ),
)
class ChatView(APIView):
    """
    POST /api/chat/

    Recibe `message` (obligatorio) y `conversation_id` (opcional).
    Devuelve `reply`, `conversation_id` y `fuente` ("plantilla" u "ollama").
    """
    permission_classes = [IsAuthenticated]
    throttle_scope = 'chat'

    def post(self, request):
        serializer = ChatRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        mensaje = serializer.validated_data['message']
        conversation_id = serializer.validated_data.get('conversation_id') or str(uuid.uuid4())

        respuesta = responder(mensaje)
        return Response({
            'reply': respuesta['reply'],
            'fuente': respuesta['fuente'],
            'conversation_id': conversation_id,
        }, status=status.HTTP_200_OK)
