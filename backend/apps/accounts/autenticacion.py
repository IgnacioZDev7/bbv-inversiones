"""Bloqueo de usuarios desactivados (Usuario.activo=False) en todos los caminos de acceso.

Django, allauth y SimpleJWT solo revisan `is_active`. El sistema desactiva
usuarios con `activo`, así que aquí se exige que ambos estén en True:

- Backends de autenticación: el login con correo y contraseña (dj-rest-auth
  usa authenticate(), que pasa por estos backends) y la sesión de Django.
- AutenticacionJWT: un access token emitido antes de la desactivación deja de
  servir en la siguiente petición.
- usuario_puede_autenticarse: regla de SimpleJWT para el refresh.
- BloqueoUsuarioInactivoMixin: última barrera en las vistas de login (correo
  y Google), antes de emitir los tokens.
"""
from allauth.account.auth_backends import AuthenticationBackend
from django.contrib.auth import logout as django_logout
from django.contrib.auth.backends import ModelBackend
from rest_framework.exceptions import AuthenticationFailed, ValidationError
from rest_framework_simplejwt.authentication import JWTAuthentication

MENSAJE_INACTIVO = "La cuenta está desactivada."


def usuario_puede_autenticarse(usuario):
    return bool(
        usuario is not None
        and getattr(usuario, "is_active", False)
        and getattr(usuario, "activo", True)
    )


class BackendModeloActivo(ModelBackend):
    def user_can_authenticate(self, user):
        return usuario_puede_autenticarse(user)


class BackendAllauthActivo(AuthenticationBackend):
    def user_can_authenticate(self, user):
        return usuario_puede_autenticarse(user)


class AutenticacionJWT(JWTAuthentication):
    def get_user(self, validated_token):
        usuario = super().get_user(validated_token)
        if not usuario_puede_autenticarse(usuario):
            raise AuthenticationFailed(MENSAJE_INACTIVO, code="user_inactive")
        return usuario


class BloqueoUsuarioInactivoMixin:
    """Para vistas LoginView de dj-rest-auth: rechaza al usuario desactivado
    antes de emitir los tokens. Si allauth ya abrió una sesión (login con
    Google de un usuario existente), la cierra."""

    def login(self):
        usuario = self.serializer.validated_data["user"]
        if not usuario_puede_autenticarse(usuario):
            peticion = getattr(self.request, "_request", self.request)
            if getattr(getattr(peticion, "user", None), "is_authenticated", False):
                django_logout(peticion)
            raise ValidationError({"non_field_errors": [MENSAJE_INACTIVO]})
        return super().login()
