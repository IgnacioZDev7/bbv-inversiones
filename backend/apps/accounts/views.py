from allauth.socialaccount.providers.google.views import GoogleOAuth2Adapter
from allauth.socialaccount.providers.oauth2.client import OAuth2Client
from dj_rest_auth.jwt_auth import get_refresh_view
from dj_rest_auth.registration.views import SocialLoginView
from dj_rest_auth.views import LoginView
from django.conf import settings
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from api.serializers.accounts import UsuarioSerializer
from apps.accounts.autenticacion import BloqueoUsuarioInactivoMixin

class GoogleLogin(BloqueoUsuarioInactivoMixin, SocialLoginView):
    """
    Vista para autenticación con Google.
    Recibe un 'access_token' de Google en el body.
    """
    adapter_class = GoogleOAuth2Adapter
    client_class = OAuth2Client
    throttle_scope = "login"

    @property
    def callback_url(self):
        """URL del frontend (variable de entorno FRONTEND_URL)."""
        return settings.FRONTEND_URL


class LoginConContrasenaView(BloqueoUsuarioInactivoMixin, LoginView):
    """Login con email y contraseña de dj-rest-auth, con el límite del alcance 'login'."""
    throttle_scope = "login"


class RefrescarTokenView(get_refresh_view()):
    """Refresh de JWT (con rotación y blacklist), con su propio límite de peticiones."""
    throttle_scope = "token_refresh"


class UserMeView(APIView):
    """
    Retorna la información del usuario autenticado.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        serializer = UsuarioSerializer(request.user)
        return Response(serializer.data)
