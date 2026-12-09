"""Registro de eventos de seguridad en el logger 'seguridad' (ver LOGGING en settings).

- Login correcto y fallido: señales user_logged_in y user_login_failed de Django
  (las mismas que alimentan la bitácora de auditoría).
- Accesos denegados (401/403) de la API: manejador de excepciones de DRF.

Nunca se registran contraseñas ni tokens.
"""
import logging

from django.contrib.auth.signals import user_logged_in, user_login_failed
from rest_framework.views import exception_handler

logger = logging.getLogger("seguridad")

LARGO_MAXIMO_IDENTIFICADOR = 150


def _ip(peticion):
    if peticion is None:
        return "-"
    meta = getattr(peticion, "META", {})
    reenviada = meta.get("HTTP_X_FORWARDED_FOR", "")
    return (reenviada.split(",")[0].strip() if reenviada else meta.get("REMOTE_ADDR")) or "-"


def al_iniciar_sesion(sender, request, user, **kwargs):
    logger.info("Login correcto: usuario=%s ip=%s", user.pk, _ip(request))


def al_fallar_inicio_de_sesion(sender, credentials, request=None, **kwargs):
    identificador = str(credentials.get("email") or credentials.get("username") or "")
    logger.warning(
        "Login fallido: identificador=%r ip=%s",
        identificador[:LARGO_MAXIMO_IDENTIFICADOR], _ip(request),
    )


def manejador_excepciones(exc, context):
    """El de DRF, más una línea en el log ante 401 y 403."""
    respuesta = exception_handler(exc, context)
    if respuesta is not None and respuesta.status_code in (401, 403):
        peticion = context.get("request")
        usuario = getattr(peticion, "user", None)
        logger.warning(
            "Acceso denegado %s: %s %s usuario=%s ip=%s",
            respuesta.status_code,
            getattr(peticion, "method", "-"),
            getattr(peticion, "path", "-"),
            usuario.pk if getattr(usuario, "is_authenticated", False) else "anonimo",
            _ip(peticion),
        )
    return respuesta


def conectar():
    user_logged_in.connect(al_iniciar_sesion, dispatch_uid="seguridad-login")
    user_login_failed.connect(al_fallar_inicio_de_sesion, dispatch_uid="seguridad-login-fallido")
