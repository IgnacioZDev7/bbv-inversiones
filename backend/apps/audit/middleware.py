"""Middleware que abre el contexto de auditoría de cada petición HTTP."""
from apps.audit.contexto import contexto_auditoria


class AuditoriaMiddleware:
    """Guarda la petición en el contexto de auditoría mientras se atiende.

    Va después de AuthenticationMiddleware. El usuario se resuelve al registrar
    cada cambio, así que también se ve el que DRF autentica con el JWT.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        with contexto_auditoria(peticion=request):
            return self.get_response(request)
