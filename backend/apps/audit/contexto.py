"""Contexto de auditoría: quién, desde dónde y por qué vía se hace un cambio.

Se guarda en una ContextVar, así que cada petición, hilo o tarea asíncrona ve
el suyo. AuditoriaMiddleware lo abre por cada petición HTTP; los comandos, el
pipeline y los hilos de fondo lo abren con `contexto_auditoria(...)`. Sin
contexto, los cambios se atribuyen al sistema (usuario nulo, origen comando).

DRF autentica en la vista, después del middleware: por eso el contexto guarda
la HttpRequest y resuelve `request.user` recién al registrar. DRF asigna el
usuario del JWT también a la HttpRequest subyacente (setter de Request.user).

Los hilos de `threading` no heredan las ContextVar: quien lance uno debe
ejecutar el destino con `contextvars.copy_context().run` o abrir su propio
`contexto_auditoria`.
"""
from contextlib import contextmanager
from contextvars import ContextVar

from rest_framework.settings import api_settings

ORIGEN_API = "api"
ORIGEN_ADMIN = "admin"
ORIGEN_COMANDO = "comando"
ORIGEN_PIPELINE = "pipeline"

LARGO_MAXIMO_USER_AGENT = 255

_contexto = ContextVar("contexto_auditoria", default=None)


def _peticion_django(peticion):
    """La HttpRequest de Django aunque se reciba la Request de DRF."""
    return getattr(peticion, "_request", peticion)


def origen_de_ruta(ruta):
    return ORIGEN_ADMIN if (ruta or "").startswith("/admin/") else ORIGEN_API


def ip_de_peticion(peticion):
    """IP del cliente. Con NUM_PROXIES (proxies de confianza) toma la entrada
    correspondiente de X-Forwarded-For; si no, REMOTE_ADDR, que no se puede
    falsificar desde el cliente."""
    meta = peticion.META
    proxies = api_settings.NUM_PROXIES
    reenviada = meta.get("HTTP_X_FORWARDED_FOR")
    if proxies and reenviada:
        direcciones = [d.strip() for d in reenviada.split(",") if d.strip()]
        if direcciones:
            return direcciones[-min(proxies, len(direcciones))]
    return meta.get("REMOTE_ADDR") or None


def _usuario_de_peticion(peticion):
    if peticion is None:
        return None
    usuario = getattr(peticion, "user", None)
    if usuario is not None and getattr(usuario, "is_authenticated", False):
        return usuario
    return None


class _Estado:
    """Contexto abierto. `usuario` explícito tiene prioridad sobre el de la petición."""

    def __init__(self, peticion=None, usuario=None, origen=None, padre=None):
        self.peticion = _peticion_django(peticion) if peticion is not None else None
        self.padre = padre
        self._usuario = usuario
        self._origen = origen
        # Grupos de cada usuario antes del primer cambio de rol en este contexto:
        # {id_usuario: [nombres]}. Se cierran en un solo CAMBIO_ROL al salir.
        self.roles_pendientes = {}

    def _heredado(self, atributo):
        return getattr(self.padre, atributo) if self.padre is not None else None

    @property
    def usuario(self):
        if self._usuario is not None:
            return self._usuario
        if self.peticion is not None:
            return _usuario_de_peticion(self.peticion)
        return self._heredado("usuario")

    @property
    def origen(self):
        if self._origen:
            return self._origen
        if self.peticion is not None:
            return origen_de_ruta(self.peticion.path)
        return self._heredado("origen") or ORIGEN_COMANDO

    @property
    def ip(self):
        if self.peticion is not None:
            return ip_de_peticion(self.peticion)
        return self._heredado("ip")

    @property
    def user_agent(self):
        if self.peticion is not None:
            return (self.peticion.META.get("HTTP_USER_AGENT") or "")[:LARGO_MAXIMO_USER_AGENT]
        return self._heredado("user_agent") or ""


def estado_actual():
    """El contexto abierto, o None si no hay ninguno (cambio del sistema)."""
    return _contexto.get()


def contexto_actual():
    """Datos del contexto vigente: usuario, origen, ip y user_agent."""
    estado = _contexto.get()
    if estado is None:
        return {"usuario": None, "origen": ORIGEN_COMANDO, "ip": None, "user_agent": ""}
    return {
        "usuario": estado.usuario,
        "origen": estado.origen,
        "ip": estado.ip,
        "user_agent": estado.user_agent,
    }


@contextmanager
def contexto_auditoria(usuario=None, origen=None, peticion=None):
    """Abre un contexto de auditoría. Hereda del contexto vigente lo que no se
    indique (p. ej. un hilo que conserva la IP de la petición que lo lanzó)."""
    from apps.audit.senales import cerrar_cambios_de_rol

    estado = _Estado(peticion=peticion, usuario=usuario, origen=origen, padre=_contexto.get())
    token = _contexto.set(estado)
    try:
        yield estado
    finally:
        try:
            cerrar_cambios_de_rol(estado)
        finally:
            _contexto.reset(token)
